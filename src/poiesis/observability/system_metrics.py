"""
Real-time System Metrics Collector for Poiesis Telemetry HUD.
Collects non-blocking CPU, GPU (via direct native NVML C-bindings), Network I/O, and Memory (RAM) statistics.
"""
import asyncio
import ctypes
import shutil
import subprocess
import time
from typing import Any, Dict, Optional

import psutil

try:
    import torch
    HAS_TORCH = True
except ImportError:
    HAS_TORCH = False


# Ctypes definitions for NVML C-API (0ms latency, zero subprocess overhead)
class _NVMLMemory(ctypes.Structure):
    _fields_ = [
        ("total", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("used", ctypes.c_ulonglong),
    ]


class _NVMLUtilization(ctypes.Structure):
    _fields_ = [
        ("gpu", ctypes.c_uint),
        ("memory", ctypes.c_uint),
    ]


class SystemMetricsCollector:
    """
    Collects real-time hardware telemetry without blocking the asyncio turn loop.
    Maintains state for differential calculations (such as network throughput).
    """

    def __init__(self):
        self._last_net_time: float = time.monotonic()
        net = psutil.net_io_counters()
        self._last_bytes_recv: int = net.bytes_recv
        self._last_bytes_sent: int = net.bytes_sent
        self._last_rx_rate: float = 0.0
        self._last_tx_rate: float = 0.0

        # Prime CPU percent measurement
        psutil.cpu_percent(interval=None)

        self._nvml = None
        self._nvml_dev = None
        self._nvml_name: Optional[str] = None
        self._init_nvml()

        # Telemetry TTL cache (2.0s) to prevent backend CPU thrashing under polling
        self._cached_metrics: Optional[Dict[str, Any]] = None
        self._last_metrics_time: float = 0.0

    def _init_nvml(self):
        """Attempt to initialize native libnvidia-ml.so.1 bindings."""
        try:
            self._nvml = ctypes.CDLL("libnvidia-ml.so.1")
            self._nvml.nvmlInit_v2()
            dev = ctypes.c_void_p()
            self._nvml.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev))
            self._nvml_dev = dev

            name_buf = ctypes.create_string_buffer(96)
            self._nvml.nvmlDeviceGetName(dev, name_buf, 96)
            self._nvml_name = name_buf.value.decode("utf-8", errors="replace")
        except Exception:
            self._nvml = None
            self._nvml_dev = None
            self._nvml_name = None

    def _get_network_rates(self) -> Dict[str, float]:
        now = time.monotonic()
        dt = max(now - self._last_net_time, 0.001)

        try:
            net = psutil.net_io_counters()
            bytes_recv = net.bytes_recv
            bytes_sent = net.bytes_sent

            rx_rate = max((bytes_recv - self._last_bytes_recv) / dt, 0.0)
            tx_rate = max((bytes_sent - self._last_bytes_sent) / dt, 0.0)

            self._last_bytes_recv = bytes_recv
            self._last_bytes_sent = bytes_sent
            self._last_net_time = now
            self._last_rx_rate = rx_rate
            self._last_tx_rate = tx_rate

            return {
                "rx_bytes_per_sec": round(rx_rate, 1),
                "tx_bytes_per_sec": round(tx_rate, 1),
                "total_rx_bytes": bytes_recv,
                "total_tx_bytes": bytes_sent,
            }
        except Exception:
            return {
                "rx_bytes_per_sec": self._last_rx_rate,
                "tx_bytes_per_sec": self._last_tx_rate,
                "total_rx_bytes": self._last_bytes_recv,
                "total_tx_bytes": self._last_bytes_sent,
            }

    def _query_gpu(self) -> Dict[str, Any]:
        """Query GPU statistics using instant native NVML bindings with graceful fallback."""
        if self._nvml and self._nvml_dev:
            try:
                mem = _NVMLMemory()
                self._nvml.nvmlDeviceGetMemoryInfo(self._nvml_dev, ctypes.byref(mem))

                util = _NVMLUtilization()
                self._nvml.nvmlDeviceGetUtilizationRates(self._nvml_dev, ctypes.byref(util))

                temp = ctypes.c_uint()
                self._nvml.nvmlDeviceGetTemperature(self._nvml_dev, 0, ctypes.byref(temp))

                return {
                    "available": True,
                    "name": self._nvml_name or "NVIDIA GPU",
                    "util_percent": float(util.gpu),
                    "vram_used_mb": round(mem.used / (1024 * 1024), 1),
                    "vram_total_mb": round(mem.total / (1024 * 1024), 1),
                    "vram_percent": round((mem.used / mem.total) * 100, 1) if mem.total else 0.0,
                    "temp_c": float(temp.value),
                }
            except Exception:
                # Re-try init next time if device handle became invalid
                self._init_nvml()

        if HAS_TORCH and torch.cuda.is_available():
            try:
                device = 0
                name = torch.cuda.get_device_name(device)
                allocated = torch.cuda.memory_allocated(device) / (1024 * 1024)
                reserved = torch.cuda.memory_reserved(device) / (1024 * 1024)
                props = torch.cuda.get_device_properties(device)
                total = props.total_memory / (1024 * 1024)
                used = reserved or allocated

                return {
                    "available": True,
                    "name": name,
                    "util_percent": 0.0,
                    "vram_used_mb": round(used, 1),
                    "vram_total_mb": round(total, 1),
                    "vram_percent": round((used / total) * 100, 1) if total else 0.0,
                    "temp_c": None,
                }
            except Exception:
                pass

        return {
            "available": False,
            "name": "No Dedicated GPU",
            "util_percent": 0.0,
            "vram_used_mb": 0.0,
            "vram_total_mb": 0.0,
            "vram_percent": 0.0,
            "temp_c": None,
        }

    async def get_metrics(self) -> Dict[str, Any]:
        """Collect all system telemetry asynchronously without blocking."""
        now_mono = time.monotonic()
        if self._cached_metrics is not None and (now_mono - self._last_metrics_time) < 2.0:
            return self._cached_metrics

        # 1. CPU
        cpu_percent = psutil.cpu_percent(interval=None)
        cpu_count = psutil.cpu_count(logical=True) or 1
        freq = psutil.cpu_freq()
        cpu_freq_mhz = round(freq.current, 1) if freq else 0.0

        # 2. Memory (RAM)
        mem = psutil.virtual_memory()

        # 3. Network rates
        net_metrics = self._get_network_rates()

        # 4. GPU (Sub-millisecond native NVML call)
        gpu_metrics = self._query_gpu()

        snapshot = {
            "timestamp": time.time(),
            "cpu": {
                "percent": round(cpu_percent, 1),
                "cores": cpu_count,
                "freq_mhz": cpu_freq_mhz,
            },
            "memory": {
                "used_bytes": mem.used,
                "total_bytes": mem.total,
                "percent": round(mem.percent, 1),
                "used_gb": round(mem.used / (1024**3), 2),
                "total_gb": round(mem.total / (1024**3), 2),
            },
            "gpu": gpu_metrics,
            "network": net_metrics,
        }
        self._cached_metrics = snapshot
        self._last_metrics_time = now_mono
        return snapshot


# Global singleton collector
_collector_instance: Optional[SystemMetricsCollector] = None


def get_system_metrics_collector() -> SystemMetricsCollector:
    global _collector_instance
    if _collector_instance is None:
        _collector_instance = SystemMetricsCollector()
    return _collector_instance
