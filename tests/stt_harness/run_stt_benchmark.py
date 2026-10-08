"""
Multi-Provider STT Benchmark Runner (TASK-2.2).

Evaluates STT providers sequentially:
- Deepgram Nova-3 (Cloud)
- SenseVoice-Small (CPU / ONNX)
- Moonshine-Base (CPU / ONNX)
- Faster-Whisper Turbo (CPU / INT8)
- Cactus Whistle (Ultra-lightweight edge)

Measures:
1. Latency (p50, p95, mean ms)
2. WER & CER against ground-truth
3. Resource footprint (Peak RAM MB, Peak VRAM MB)
4. Emotion detection metrics (Precision, Recall, F1)

Generates comparison JSON report in `tests/stt_harness/reports/`.
"""
import argparse
import asyncio
from datetime import datetime
import gc
import json
import os
from pathlib import Path
import statistics
import sys
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

# Ensure repo root and tests are in python path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "src"))

load_dotenv(str(REPO_ROOT / ".env"))

from tests.stt_harness.dataset import STTUtteranceItem, load_stt_manifest
from tests.stt_harness.metrics import (
    compute_cer,
    compute_emotion_metrics,
    compute_wer,
    get_current_rss_mb,
    get_current_vram_mb,
)
from tests.stt_harness.providers import BaseBenchmarkSTTProvider, get_provider_instance

ALL_PROVIDERS = [
    "deepgram_nova3",
    "sensevoice_small",
    "moonshine_base",
    "faster_whisper_turbo",
    "cactus_whistle",
]

REPORTS_DIR = Path(__file__).resolve().parent / "reports"


def clear_memory() -> None:
    """Unload model and free GPU/system memory before loading next provider."""
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.synchronize()
    except ImportError:
        pass


def calculate_percentiles(values: List[float]) -> Dict[str, float]:
    """Calculate p50, p95, and mean for a list of values."""
    if not values:
        return {"p50": 0.0, "p95": 0.0, "mean": 0.0}
    sorted_vals = sorted(values)
    n = len(sorted_vals)

    def get_pct(p: float) -> float:
        idx = int(round(p * (n - 1)))
        return sorted_vals[min(max(idx, 0), n - 1)]

    return {
        "p50": round(get_pct(0.50), 2),
        "p95": round(get_pct(0.95), 2),
        "mean": round(statistics.mean(values), 2),
    }


async def benchmark_provider(
    provider_name: str,
    utterances: List[STTUtteranceItem],
    max_samples: Optional[int] = None,
) -> Dict[str, Any]:
    """Benchmark a single STT provider across utterance dataset."""
    sample_set = utterances[:max_samples] if max_samples else utterances
    provider: BaseBenchmarkSTTProvider = get_provider_instance(provider_name)

    print(f"\n--- Initializing Provider: {provider_name} ---")
    await provider.initialize()

    per_sample_results: List[Dict[str, Any]] = []
    latencies: List[float] = []
    wers: List[float] = []
    cers: List[float] = []
    rams: List[float] = []
    vrams: List[float] = []
    em_preds: List[Optional[str]] = []
    em_gts: List[str] = []

    for idx, item in enumerate(sample_set, 1):
        pcm_bytes = item.get_pcm_bytes()
        wav_bytes = item.get_audio_bytes()

        try:
            out = await provider.transcribe(pcm_bytes=pcm_bytes, wav_bytes=wav_bytes)
            wer_score = compute_wer(item.transcript, out.transcript)
            cer_score = compute_cer(item.transcript, out.transcript)

            latencies.append(out.latency_ms)
            wers.append(wer_score)
            cers.append(cer_score)
            rams.append(out.ram_mb)
            vrams.append(out.vram_mb)
            em_preds.append(out.emotion)
            em_gts.append(item.emotion_ground_truth)

            sample_record = {
                "id": item.id,
                "category": item.category,
                "ground_truth": item.transcript,
                "hypothesis": out.transcript,
                "emotion_ground_truth": item.emotion_ground_truth,
                "emotion_predicted": out.emotion,
                "latency_ms": out.latency_ms,
                "wer": round(wer_score, 4),
                "cer": round(cer_score, 4),
                "ram_mb": out.ram_mb,
                "vram_mb": out.vram_mb,
                "is_fallback": out.is_fallback,
            }
            per_sample_results.append(sample_record)

            if idx % 10 == 0 or idx == len(sample_set):
                print(f"[{provider_name}] Processed {idx}/{len(sample_set)} clips | last WER={wer_score:.2f} Lat={out.latency_ms:.1f}ms")

        except Exception as exc:
            print(f"[{provider_name}] Error on {item.id}: {exc}")
            per_sample_results.append({
                "id": item.id,
                "error": str(exc),
                "ground_truth": item.transcript,
                "hypothesis": "",
                "wer": 1.0,
                "cer": 1.0,
                "latency_ms": 0.0,
            })

    print(f"--- Teardown Provider: {provider_name} ---")
    await provider.teardown()
    clear_memory()

    # Aggregate metrics
    lat_stats = calculate_percentiles(latencies)
    wer_mean = round(statistics.mean(wers), 4) if wers else 1.0
    cer_mean = round(statistics.mean(cers), 4) if cers else 1.0
    peak_ram = round(max(rams), 2) if rams else get_current_rss_mb()
    peak_vram = round(max(vrams), 2) if vrams else get_current_vram_mb()
    emotion_report = compute_emotion_metrics(em_gts, em_preds)

    return {
        "provider": provider_name,
        "is_local": provider.is_local,
        "supports_emotion": provider.supports_emotion,
        "samples_evaluated": len(sample_set),
        "metrics": {
            "wer": wer_mean,
            "cer": cer_mean,
            "latency_p50_ms": lat_stats["p50"],
            "latency_p95_ms": lat_stats["p95"],
            "latency_mean_ms": lat_stats["mean"],
            "peak_ram_mb": peak_ram,
            "peak_vram_mb": peak_vram,
            "emotion_f1": emotion_report.get("f1_score", 0.0),
            "emotion_supported": emotion_report.get("supported", False),
        },
        "emotion_details": emotion_report,
        "per_sample_results": per_sample_results,
    }


async def run_benchmark(
    providers: List[str],
    max_samples: Optional[int] = None,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Runs sequential benchmark across selected STT providers."""
    utterances = load_stt_manifest()
    print(f"Loaded {len(utterances)} test utterances from manifest.")
    print(f"Target STT candidates: {providers}")

    results_by_provider: Dict[str, Any] = {}
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    for p_name in providers:
        res = await benchmark_provider(p_name, utterances, max_samples=max_samples)
        results_by_provider[p_name] = res

    # Comparison summary table
    summary_table = []
    for p_name, data in results_by_provider.items():
        m = data["metrics"]
        summary_table.append({
            "provider": p_name,
            "wer": m["wer"],
            "cer": m["cer"],
            "latency_p50": m["latency_p50_ms"],
            "latency_p95": m["latency_p95_ms"],
            "peak_ram_mb": m["peak_ram_mb"],
            "peak_vram_mb": m["peak_vram_mb"],
            "emotion_f1": m["emotion_f1"],
        })

    report = {
        "timestamp": timestamp,
        "total_utterances": len(utterances),
        "evaluated_utterances": max_samples or len(utterances),
        "summary": summary_table,
        "details": results_by_provider,
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_file = output_path or (REPORTS_DIR / f"stt_benchmark_{timestamp}.json")
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"\n========================================================")
    print(f"STT Benchmark Complete! Report written to:")
    print(f"{report_file}")
    print(f"========================================================\n")
    print_summary_table(summary_table)

    return report


def print_summary_table(rows: List[Dict[str, Any]]) -> None:
    """Print an ASCII comparison table to stdout."""
    header = f"{'Provider':<24} | {'WER':<7} | {'CER':<7} | {'Lat p50':<9} | {'Lat p95':<9} | {'RAM (MB)':<9} | {'VRAM (MB)':<9} | {'Emotion F1':<10}"
    divider = "-" * len(header)
    print(header)
    print(divider)
    for r in rows:
        print(
            f"{r['provider']:<24} | {r['wer']:<7.4f} | {r['cer']:<7.4f} | "
            f"{r['latency_p50']:<9.1f} | {r['latency_p95']:<9.1f} | "
            f"{r['peak_ram_mb']:<9.1f} | {r['peak_vram_mb']:<9.1f} | {r['emotion_f1']:<10.4f}"
        )
    print(divider)


def parse_args():
    parser = argparse.ArgumentParser(description="Multi-Provider STT Benchmark Runner")
    parser.add_argument(
        "--providers",
        nargs="+",
        default=["all"],
        help=f"List of providers to run, or 'all'. Choices: {ALL_PROVIDERS}",
    )
    parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Maximum number of audio samples to test per provider (default: all 115)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Custom path to save JSON report",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    target_providers = ALL_PROVIDERS if "all" in args.providers else args.providers
    out_path = Path(args.output) if args.output else None

    asyncio.run(run_benchmark(providers=target_providers, max_samples=args.max_samples, output_path=out_path))
