"""
Unit tests for STT Utterance Dataset and Audio Files (TASK-2.1).
"""
import wave
import pytest
from tests.stt_harness.dataset import (
    load_stt_manifest,
    get_utterances_by_category,
    get_utterances_by_emotion,
    UTTERANCES_DIR,
)


def test_manifest_loads_and_has_at_least_100_items():
    items = load_stt_manifest()
    assert len(items) >= 100, f"Expected at least 100 items, got {len(items)}"


def test_manifest_categories_coverage():
    items = load_stt_manifest()
    categories = {item.category for item in items}
    required_categories = {
        "short_command",
        "medium_sentence",
        "long_compound",
        "edge_case",
        "accented_speech",
        "noisy_variant",
        "frustrated_command",
        "rushed_command",
        "excited_command",
        "calm_command",
    }
    for req in required_categories:
        assert req in categories, f"Missing required category: {req}"


def test_audio_files_exist_and_are_valid_16khz_mono_wav():
    items = load_stt_manifest()
    # Check all files exist and format is 16kHz mono 16-bit PCM
    for item in items:
        path = item.audio_path
        assert path.exists(), f"Audio file missing: {path}"
        assert path.stat().st_size > 44, f"Audio file empty: {path}"

        with wave.open(str(path), "rb") as wf:
            assert wf.getnchannels() == 1, f"{item.file} must be mono, got {wf.getnchannels()} channels"
            assert wf.getframerate() == 16000, f"{item.file} must be 16kHz, got {wf.getframerate()}Hz"
            assert wf.getsampwidth() == 2, f"{item.file} must be 16-bit PCM (2 bytes), got {wf.getsampwidth()} bytes"
            duration = wf.getnframes() / float(wf.getframerate())
            assert duration > 0.5, f"{item.file} duration too short: {duration}s"


def test_get_pcm_bytes_returns_valid_payload():
    items = load_stt_manifest()
    first = items[0]
    pcm = first.get_pcm_bytes()
    assert isinstance(pcm, bytes)
    assert len(pcm) > 0
    # 16-bit = 2 bytes per sample, 16000 samples/sec -> length must be even
    assert len(pcm) % 2 == 0


def test_emotion_filtering():
    frustrated = get_utterances_by_emotion("frustrated")
    assert len(frustrated) >= 4
    for item in frustrated:
        assert item.emotion_ground_truth == "frustrated"

    calm = get_utterances_by_emotion("calm")
    assert len(calm) >= 4
    for item in calm:
        assert item.emotion_ground_truth == "calm"


def test_category_filtering():
    short = get_utterances_by_category("short_command")
    assert len(short) >= 15
    for item in short:
        assert item.category == "short_command"
