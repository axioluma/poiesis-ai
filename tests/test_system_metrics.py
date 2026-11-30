"""
Tests for Real-time System Metrics Collector and /system/telemetry API (TASK: Cyberpunk Telemetry HUD).
"""
import pytest
import torch
from poiesis.observability.system_metrics import get_system_metrics_collector


@pytest.mark.asyncio
async def test_system_metrics_collector():
    collector = get_system_metrics_collector()
    metrics = await collector.get_metrics()

    assert "timestamp" in metrics
    assert "cpu" in metrics
    assert "memory" in metrics
    assert "gpu" in metrics
    assert "network" in metrics

    # CPU checks
    assert isinstance(metrics["cpu"]["percent"], (int, float))
    assert metrics["cpu"]["cores"] >= 1

    # Memory checks
    assert metrics["memory"]["total_bytes"] > 0
    assert metrics["memory"]["used_bytes"] > 0
    assert 0.0 <= metrics["memory"]["percent"] <= 100.0

    # GPU checks
    assert isinstance(metrics["gpu"]["available"], bool)
    if metrics["gpu"]["available"]:
        assert metrics["gpu"]["vram_total_mb"] > 0
        assert "name" in metrics["gpu"]

    # Network checks
    assert "rx_bytes_per_sec" in metrics["network"]
    assert "tx_bytes_per_sec" in metrics["network"]

    # Mandatory hardware / GPU teardown
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
