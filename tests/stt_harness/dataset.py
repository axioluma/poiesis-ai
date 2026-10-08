"""
STT Utterance Dataset Loader & Validator (TASK-2.1).
Loads ground-truth speech utterances from `tests/stt_harness/utterances/manifest.json`.
"""
from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
import wave

UTTERANCES_DIR = Path(__file__).resolve().parent / "utterances"
MANIFEST_PATH = UTTERANCES_DIR / "manifest.json"


@dataclass
class STTUtteranceItem:
    """Represents a single ground-truth audio test utterance in the STT harness."""
    id: str
    file: str
    transcript: str
    category: str
    emotion_ground_truth: str
    voice: Optional[str] = None
    duration_seconds: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def audio_path(self) -> Path:
        return UTTERANCES_DIR / self.file

    def get_audio_bytes(self) -> bytes:
        if not self.audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {self.audio_path}")
        return self.audio_path.read_bytes()

    def get_pcm_bytes(self) -> bytes:
        """Reads raw 16kHz 16-bit mono PCM payload without WAV header."""
        with wave.open(str(self.audio_path), "rb") as wf:
            return wf.readframes(wf.getnframes())

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "STTUtteranceItem":
        known_keys = {"id", "file", "transcript", "category", "emotion_ground_truth", "voice", "duration_seconds"}
        extra = {k: v for k, v in data.items() if k not in known_keys}
        return cls(
            id=data["id"],
            file=data["file"],
            transcript=data["transcript"],
            category=data.get("category", "general"),
            emotion_ground_truth=data.get("emotion_ground_truth", "neutral"),
            voice=data.get("voice"),
            duration_seconds=data.get("duration_seconds"),
            metadata=extra,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "file": self.file,
            "transcript": self.transcript,
            "category": self.category,
            "emotion_ground_truth": self.emotion_ground_truth,
            "voice": self.voice,
            "duration_seconds": self.duration_seconds,
            **self.metadata,
        }


def load_stt_manifest(manifest_path: Optional[Path] = None) -> List[STTUtteranceItem]:
    """Load and validate all ground-truth STT test utterances from manifest.json."""
    path = manifest_path or MANIFEST_PATH
    if not path.exists():
        raise FileNotFoundError(f"STT manifest not found at {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError(f"STT manifest must be a JSON array, got {type(data)}")

    items = [STTUtteranceItem.from_dict(d) for d in data]
    return items


def get_utterances_by_category(category: str, manifest_path: Optional[Path] = None) -> List[STTUtteranceItem]:
    """Filter utterances by category (e.g. 'short_command', 'noisy_variant')."""
    items = load_stt_manifest(manifest_path)
    return [item for item in items if item.category == category]


def get_utterances_by_emotion(emotion: str, manifest_path: Optional[Path] = None) -> List[STTUtteranceItem]:
    """Filter utterances by emotion ground truth (e.g. 'frustrated', 'excited')."""
    items = load_stt_manifest(manifest_path)
    return [item for item in items if item.emotion_ground_truth == emotion]
