"""
STT Evaluation Metrics & System Resource Profiler (TASK-2.2).
Provides:
- Text normalization (whisper-style basic normalization)
- Pure-Python Word Error Rate (WER) & Character Error Rate (CER) via Levenshtein DP
- Emotion classification evaluation (Precision, Recall, F1-score macro/micro)
- System resource profiler (Peak RAM MB, Peak VRAM MB, CPU time, Wall latency)
"""
import os
import re
import string
import subprocess
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    import resource
except ImportError:
    resource = None  # Windows fallback if applicable


def normalize_text(text: str) -> str:
    """
    Standardize text for fair acoustic comparison:
    - Lowercase
    - Remove punctuation (except keep alphanumeric and single spaces)
    - Normalize whitespace
    """
    if not text:
        return ""
    text = text.lower().strip()
    # Remove standard punctuation
    text = re.sub(rf"[{re.escape(string.punctuation)}]", " ", text)
    # Collapse multiple whitespaces
    text = re.sub(r"\s+", " ", text).strip()
    return text


def levenshtein_distance(seq1: List[Any], seq2: List[Any]) -> int:
    """Computes Levenshtein edit distance between two sequences via DP."""
    n = len(seq1)
    m = len(seq2)
    if n == 0:
        return m
    if m == 0:
        return n

    # Row-based DP for memory efficiency O(min(n, m))
    dp = list(range(m + 1))

    for i in range(1, n + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, m + 1):
            temp = dp[j]
            cost = 0 if seq1[i - 1] == seq2[j - 1] else 1
            dp[j] = min(
                dp[j] + 1,       # deletion
                dp[j - 1] + 1,   # insertion
                prev + cost      # substitution
            )
            prev = temp

    return dp[m]


def compute_wer(reference: str, hypothesis: str, normalize: bool = True) -> float:
    """
    Compute Word Error Rate (WER): edit_distance(ref_words, hyp_words) / len(ref_words).
    Returns float in range [0.0, ...] (can exceed 1.0 if insertions > reference length).
    """
    if normalize:
        ref_norm = normalize_text(reference)
        hyp_norm = normalize_text(hypothesis)
    else:
        ref_norm = reference.strip()
        hyp_norm = hypothesis.strip()

    ref_words = ref_norm.split()
    hyp_words = hyp_norm.split()

    if not ref_words:
        return 0.0 if not hyp_words else float(len(hyp_words))

    edits = levenshtein_distance(ref_words, hyp_words)
    return edits / len(ref_words)


def compute_cer(reference: str, hypothesis: str, normalize: bool = True) -> float:
    """
    Compute Character Error Rate (CER): edit_distance(ref_chars, hyp_chars) / len(ref_chars).
    Ignores whitespace differences when normalized.
    """
    if normalize:
        ref_norm = "".join(normalize_text(reference).split())
        hyp_norm = "".join(normalize_text(hypothesis).split())
    else:
        ref_norm = reference
        hyp_norm = hypothesis

    if not ref_norm:
        return 0.0 if not hyp_norm else float(len(hyp_norm))

    ref_chars = list(ref_norm)
    hyp_chars = list(hyp_norm)

    edits = levenshtein_distance(ref_chars, hyp_chars)
    return edits / len(ref_chars)


def compute_emotion_metrics(
    ground_truths: List[str],
    predictions: List[Optional[str]]
) -> Dict[str, Any]:
    """
    Calculate classification metrics for emotion tags:
    Precision, Recall, and F1-score across all unique emotion classes.
    """
    valid_pairs = []
    for gt, pred in zip(ground_truths, predictions):
        if pred is not None:
            valid_pairs.append((str(gt).lower().strip(), str(pred).lower().strip()))

    if not valid_pairs:
        return {
            "supported": False,
            "sample_count": 0,
            "f1_score": 0.0,
            "macro_f1": 0.0,
            "precision": 0.0,
            "recall": 0.0,
            "class_metrics": {},
        }

    classes = sorted(list({gt for gt, _ in valid_pairs} | {pred for _, pred in valid_pairs}))
    class_stats = {c: {"tp": 0, "fp": 0, "fn": 0} for c in classes}

    for gt, pred in valid_pairs:
        if gt == pred:
            class_stats[gt]["tp"] += 1
        else:
            class_stats[pred]["fp"] += 1
            class_stats[gt]["fn"] += 1

    per_class = {}
    f1_list = []
    prec_list = []
    rec_list = []

    for c, stats in class_stats.items():
        tp = stats["tp"]
        fp = stats["fp"]
        fn = stats["fn"]
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * p * r) / (p + r) if (p + r) > 0 else 0.0
        per_class[c] = {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4), "support": tp + fn}
        f1_list.append(f1)
        prec_list.append(p)
        rec_list.append(r)

    macro_f1 = sum(f1_list) / len(f1_list) if f1_list else 0.0
    macro_prec = sum(prec_list) / len(prec_list) if prec_list else 0.0
    macro_rec = sum(rec_list) / len(rec_list) if rec_list else 0.0

    return {
        "supported": True,
        "sample_count": len(valid_pairs),
        "f1_score": round(macro_f1, 4),
        "macro_f1": round(macro_f1, 4),
        "precision": round(macro_prec, 4),
        "recall": round(macro_rec, 4),
        "class_metrics": per_class,
    }


def get_current_rss_mb() -> float:
    """Return current process Resident Set Size (RSS) in MB."""
    if os.path.exists("/proc/self/statm"):
        try:
            with open("/proc/self/statm", "r") as f:
                parts = f.read().split()
                # 2nd column is resident pages
                pages = int(parts[1])
                page_size = os.sysconf("SC_PAGE_SIZE")
                return (pages * page_size) / (1024 * 1024)
        except Exception:
            pass

    if resource is not None:
        usage = resource.getrusage(resource.RUSAGE_SELF)
        # On Linux ru_maxrss is in KiB; on macOS it's in bytes
        return usage.ru_maxrss / 1024.0

    return 0.0


def get_current_vram_mb() -> float:
    """Query NVIDIA GPU memory used by current processes via nvidia-smi if available."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=1.0,
            text=True
        )
        my_pid = str(os.getpid())
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2 and parts[0] == my_pid:
                return float(parts[1])
    except Exception:
        pass
    return 0.0


class ResourceTracker:
    """Context manager to measure latency, peak RAM, and peak VRAM during transcription."""

    def __init__(self):
        self.start_wall_time = 0.0
        self.elapsed_ms = 0.0
        self.ram_before = 0.0
        self.ram_after = 0.0
        self.vram_before = 0.0
        self.vram_after = 0.0

    def __enter__(self):
        self.ram_before = get_current_rss_mb()
        self.vram_before = get_current_vram_mb()
        self.start_wall_time = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.elapsed_ms = (time.perf_counter() - self.start_wall_time) * 1000.0
        self.ram_after = get_current_rss_mb()
        self.vram_after = get_current_vram_mb()
