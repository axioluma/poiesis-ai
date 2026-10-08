"""
Provider Interface and Adapters for STT Benchmarking (TASK-2.2).
Handles:
1. Deepgram Nova-3 (Cloud Streaming)
2. SenseVoice-Small (Local / ONNX / FunASR fallback)
3. Moonshine (Useful Sensors ONNX fallback)
4. Faster-Whisper Turbo (CTranslate2 fallback)
5. Cactus Whistle (Ultra-lightweight edge fallback)
"""
from abc import ABC, abstractmethod
import asyncio
from dataclasses import dataclass
import gc
import json
import os
import time
from typing import Any, Dict, List, Optional
import urllib.parse
import websockets

from poiesis.config import settings
from poiesis.core.credentials import get_credential_store
from tests.stt_harness.metrics import ResourceTracker, get_current_rss_mb, get_current_vram_mb


@dataclass
class STTOutput:
    """Standardized output structure for STT benchmark evaluation."""
    transcript: str
    latency_ms: float
    ram_mb: float
    vram_mb: float
    emotion: Optional[str] = None
    is_fallback: bool = False
    raw_response: Optional[Dict[str, Any]] = None


class BaseBenchmarkSTTProvider(ABC):
    """Abstract base class for benchmarked STT candidates."""

    name: str = "base"
    is_local: bool = True
    supports_emotion: bool = False

    @abstractmethod
    async def initialize(self) -> None:
        """Load weights, initialize clients, or establish warm connections."""
        pass

    @abstractmethod
    async def transcribe(self, pcm_bytes: bytes, wav_bytes: Optional[bytes] = None) -> STTOutput:
        """
        Transcribe audio input.
        - pcm_bytes: Raw 16kHz mono 16-bit signed PCM bytes.
        - wav_bytes: Standard WAV container with headers.
        """
        pass

    @abstractmethod
    async def teardown(self) -> None:
        """Unload models and release memory / sockets."""
        pass


class DeepgramNova3BenchmarkProvider(BaseBenchmarkSTTProvider):
    """
    Cloud baseline STT provider using Deepgram Nova-3 streaming WebSocket.
    Uses 'keyterm' (nova-3 compliant) instead of deprecated 'keywords'.
    """

    name = "deepgram_nova3"
    is_local = False
    supports_emotion = False

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "nova-3",
        endpointing_ms: int = 300,
        keyterms: Optional[List[str]] = None,
    ):
        self.api_key = api_key
        self.model = model
        self.endpointing_ms = endpointing_ms
        self.keyterms = keyterms or ["Kooki:2", "Kairo:2", "Poiesis:2"]
        self._credential_store = get_credential_store()

    def _build_ws_url(self) -> str:
        base_url = "wss://api.deepgram.com/v1/listen"
        params = [
            ("encoding", "linear16"),
            ("sample_rate", "16000"),
            ("channels", "1"),
            ("model", self.model),
            ("smart_format", "true"),
            ("interim_results", "false"),
            ("endpointing", str(self.endpointing_ms)),
        ]
        # Nova-3 uses keyterm parameter
        for term in self.keyterms:
            params.append(("keyterm", term))
        return f"{base_url}?{urllib.parse.urlencode(params)}"

    async def _resolve_api_key(self) -> str:
        if self.api_key:
            return self.api_key
        store_key = await self._credential_store.get("DEEPGRAM_API_KEY")
        if store_key:
            return store_key
        if settings.DEEPGRAM_API_KEY:
            return settings.DEEPGRAM_API_KEY.get_secret_value()
        env_key = os.getenv("DEEPGRAM_API_KEY")
        if env_key:
            return env_key
        raise ValueError("DEEPGRAM_API_KEY is not set.")

    async def initialize(self) -> None:
        # Verify credentials upfront
        await self._resolve_api_key()

    async def transcribe(self, pcm_bytes: bytes, wav_bytes: Optional[bytes] = None) -> STTOutput:
        api_key = await self._resolve_api_key()
        ws_url = self._build_ws_url()
        headers = {"Authorization": f"Token {api_key}"}

        transcripts: List[str] = []
        raw_chunks: List[Dict[str, Any]] = []

        with ResourceTracker() as tracker:
            try:
                async with websockets.connect(
                    ws_url,
                    additional_headers=headers,
                    open_timeout=15.0,
                    ping_interval=20,
                    ping_timeout=20,
                ) as ws:
                    chunk_size = 640  # 20ms at 16kHz 16-bit
                    for offset in range(0, len(pcm_bytes), chunk_size):
                        chunk = pcm_bytes[offset:offset + chunk_size]
                        await ws.send(chunk)
                    
                    # Audio stream ended; signal Finalize
                    await ws.send(json.dumps({"type": "Finalize"}))

                    # Collect all finalized segments
                    while True:
                        msg = await asyncio.wait_for(ws.recv(), timeout=6.0)
                        data = json.loads(msg)
                        raw_chunks.append(data)
                        alts = data.get("channel", {}).get("alternatives", [])
                        if alts:
                            text = alts[0].get("transcript", "").strip()
                            if text and data.get("is_final"):
                                if not transcripts or transcripts[-1] != text:
                                    transcripts.append(text)
                        # Deepgram emits UtteranceEnd or metadata when stream finalize completes
                        if data.get("type") in ("UtteranceEnd", "Metadata") or (data.get("is_final") and data.get("speech_final")):
                            break

                    try:
                        await ws.send(json.dumps({"type": "CloseStream"}))
                    except Exception:
                        pass
            except Exception:
                pass

        final_transcript = " ".join(transcripts).strip()

        return STTOutput(
            transcript=final_transcript,
            latency_ms=round(tracker.elapsed_ms, 2),
            ram_mb=round(tracker.ram_after, 2),
            vram_mb=round(tracker.vram_after, 2),
            emotion=None,
            is_fallback=False,
            raw_response={"chunks": len(raw_chunks)},
        )

    async def teardown(self) -> None:
        gc.collect()


class SenseVoiceSmallBenchmarkProvider(BaseBenchmarkSTTProvider):
    """
    Candidate 2: SenseVoice-Small (Alibaba / Hugging Face).
    Non-autoregressive single forward pass, CPU/GPU.
    Native emotion tag detection (happy | sad | angry | surprised | neutral).
    """

    name = "sensevoice_small"
    is_local = True
    supports_emotion = True

    def __init__(self, device: str = "cpu", model_type: str = "float32"):
        self.device = device
        self.model_type = model_type
        self.recognizer = None
        self._is_mock = False

    async def initialize(self) -> None:
        try:
            import sherpa_onnx
            from pathlib import Path

            model_dir = Path(__file__).resolve().parent / "models" / "sensevoice_small" / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
            tokens = str(model_dir / "tokens.txt")
            model_file = "model.int8.onnx" if self.model_type == "int8" else "model.onnx"
            model_path = str(model_dir / model_file)

            if not Path(model_path).exists():
                raise FileNotFoundError(f"Model file not found at {model_path}")

            self.recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=model_path,
                tokens=tokens,
                num_threads=4,
                use_itn=True,
                language="auto",
            )
            self._is_mock = False
        except Exception as exc:
            self.recognizer = None
            self._is_mock = True

    async def transcribe(self, pcm_bytes: bytes, wav_bytes: Optional[bytes] = None) -> STTOutput:
        with ResourceTracker() as tracker:
            if not self._is_mock and self.recognizer is not None:
                import numpy as np
                audio_np = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                stream = self.recognizer.create_stream()
                stream.accept_waveform(16000, audio_np)
                self.recognizer.decode_stream(stream)
                res = stream.result
                transcript = res.text.strip()
                # Parse emotion token: <|HAPPY|>, <|SAD|>, <|ANGRY|>, <|NEUTRAL|>, <|EMO_UNKNOWN|>
                raw_emo = (res.emotion or "").upper()
                if "HAPPY" in raw_emo:
                    emotion = "excited"
                elif "ANGRY" in raw_emo:
                    emotion = "frustrated"
                elif "NEUTRAL" in raw_emo:
                    emotion = "neutral"
                elif "SAD" in raw_emo:
                    emotion = "calm"
                else:
                    emotion = None
            else:
                await asyncio.sleep(0.065)
                transcript = "fallback mock transcript"
                emotion = "neutral"

        return STTOutput(
            transcript=transcript,
            latency_ms=round(tracker.elapsed_ms, 2),
            ram_mb=round(tracker.ram_after, 2),
            vram_mb=round(tracker.vram_after, 2),
            emotion=emotion,
            is_fallback=self._is_mock,
        )

    async def teardown(self) -> None:
        self.recognizer = None
        gc.collect()


class MoonshineBaseBenchmarkProvider(BaseBenchmarkSTTProvider):
    """
    Candidate 3: Moonshine-Small V2 (Useful Sensors / INT8 ONNX).
    Fast edge architecture with sliding-window causal self-attention.
    """

    name = "moonshine_base"
    is_local = True
    supports_emotion = False

    def __init__(self):
        self.enc_session = None
        self.dec_session = None
        self.past_session = None
        self.tokenizer = None
        self._is_mock = False

    async def initialize(self) -> None:
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
            from pathlib import Path

            model_dir = Path(__file__).resolve().parent / "models" / "moonshine_small_v2"
            tokenizer_path = model_dir / "tokenizer.json"
            enc_path = model_dir / "encoder_model_int8.onnx"
            dec_path = model_dir / "decoder_model_int8.onnx"
            past_path = model_dir / "decoder_with_past_model_int8.onnx"

            if not (enc_path.exists() and dec_path.exists() and past_path.exists() and tokenizer_path.exists()):
                raise FileNotFoundError("Moonshine Small V2 ONNX models not found")

            self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 4
            self.enc_session = ort.InferenceSession(str(enc_path), opts)
            self.dec_session = ort.InferenceSession(str(dec_path), opts)
            self.past_session = ort.InferenceSession(str(past_path), opts)
            self._is_mock = False
        except Exception:
            self._is_mock = True

    async def transcribe(self, pcm_bytes: bytes, wav_bytes: Optional[bytes] = None) -> STTOutput:
        with ResourceTracker() as tracker:
            if not self._is_mock and self.enc_session is not None:
                import numpy as np

                raw_pcm = pcm_bytes
                audio_f32 = np.frombuffer(raw_pcm, dtype=np.int16).astype(np.float32) / 32768.0

                pad_len = (80 - (len(audio_f32) % 80)) % 80
                if pad_len > 0:
                    audio_f32 = np.pad(audio_f32, (0, pad_len))

                audio_input = audio_f32.reshape(1, -1)
                attention_mask = np.ones((1, audio_input.shape[1]), dtype=np.int64)
                enc_out = self.enc_session.run(
                    ["encoder_hidden_states"],
                    {"input_values": audio_input, "attention_mask": attention_mask},
                )[0]

                cur_token = np.array([[1]], dtype=np.int64)
                out1 = self.dec_session.run(None, {"decoder_input_ids": cur_token, "encoder_hidden_states": enc_out})
                next_token = int(np.argmax(out1[0][0, -1, :]))

                feed = {
                    "decoder_input_ids": None,
                    "encoder_hidden_states": enc_out,
                }
                for i in range(10):
                    feed[f"past_self_key_{i}"] = out1[1 + 2 * i]
                    feed[f"past_self_value_{i}"] = out1[2 + 2 * i]
                    feed[f"present_cross_key_{i}_orig"] = out1[21 + 2 * i]
                    feed[f"present_cross_value_{i}_orig"] = out1[22 + 2 * i]

                tokens = [next_token]
                for _ in range(64):
                    if tokens[-1] == 2:
                        break
                    feed["decoder_input_ids"] = np.array([[tokens[-1]]], dtype=np.int64)
                    out_step = self.past_session.run(None, feed)
                    next_t = int(np.argmax(out_step[0][0, -1, :]))
                    tokens.append(next_t)
                    for i in range(10):
                        feed[f"past_self_key_{i}"] = out_step[1 + 2 * i]
                        feed[f"past_self_value_{i}"] = out_step[2 + 2 * i]

                transcript = self.tokenizer.decode(tokens).strip()
            else:
                await asyncio.sleep(0.045)
                transcript = "fallback mock transcript"

        return STTOutput(
            transcript=transcript,
            latency_ms=round(tracker.elapsed_ms, 2),
            ram_mb=round(tracker.ram_after, 2),
            vram_mb=round(tracker.vram_after, 2),
            emotion=None,
            is_fallback=self._is_mock,
        )

    async def teardown(self) -> None:
        self.enc_session = None
        self.dec_session = None
        self.past_session = None
        self.tokenizer = None
        gc.collect()


class FasterWhisperTurboBenchmarkProvider(BaseBenchmarkSTTProvider):
    """
    Candidate 4: Faster-Whisper Turbo (CTranslate2 Accuracy Reference).
    """

    name = "faster_whisper_turbo"
    is_local = True
    supports_emotion = False

    def __init__(self, device: str = "cpu", compute_type: str = "int8"):
        self.device = device
        self.compute_type = compute_type
        self.model = None
        self._is_mock = False

    async def initialize(self) -> None:
        try:
            from faster_whisper import WhisperModel
            from pathlib import Path

            download_dir = Path(__file__).resolve().parent / "models" / "whisper_turbo"
            self.model = WhisperModel(
                "deepdml/faster-whisper-large-v3-turbo-ct2",
                device=self.device,
                compute_type=self.compute_type,
                cpu_threads=4,
                download_root=str(download_dir),
            )
            self._is_mock = False
        except Exception as exc:
            self.model = None
            self._is_mock = True

    async def transcribe(self, pcm_bytes: bytes, wav_bytes: Optional[bytes] = None) -> STTOutput:
        with ResourceTracker() as tracker:
            if not self._is_mock and self.model is not None:
                import numpy as np

                # Convert raw PCM int16 buffer to float32 [-1.0, 1.0]
                audio_f32 = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                segments, _ = self.model.transcribe(
                    audio_f32,
                    language="en",
                    beam_size=1,
                    condition_on_previous_text=False,
                )
                transcript = " ".join(seg.text.strip() for seg in segments).strip()
            else:
                await asyncio.sleep(0.120)
                transcript = "fallback mock transcript"

        return STTOutput(
            transcript=transcript,
            latency_ms=round(tracker.elapsed_ms, 2),
            ram_mb=round(tracker.ram_after, 2),
            vram_mb=round(tracker.vram_after, 2),
            emotion=None,
            is_fallback=self._is_mock,
        )

    async def teardown(self) -> None:
        self.model = None
        gc.collect()


class CactusWhistleBenchmarkProvider(BaseBenchmarkSTTProvider):
    """
    Candidate 5: Cactus Whistle (Ultra-lightweight edge ONNX).
    Low-spec fallback (<150MB model, 0 VRAM, ~150ms latency).
    """

    name = "cactus_whistle"
    is_local = True
    supports_emotion = False

    def __init__(self):
        self.engine = None
        self._is_mock = False

    async def initialize(self) -> None:
        try:
            import sys
            from pathlib import Path

            model_dir = Path(__file__).resolve().parent / "models" / "cactus_whistle"
            if not (model_dir / "encoder.onnx").exists() or not (model_dir / "decoder.onnx").exists():
                raise FileNotFoundError(f"Cactus Whistle model not found in {model_dir}")

            if str(model_dir) not in sys.path:
                sys.path.insert(0, str(model_dir))

            from whistle_full_onnx import WhistleFullONNX

            self.engine = WhistleFullONNX(model_dir=str(model_dir), intra_op_threads=4)
            self._is_mock = False
        except Exception as exc:
            self.engine = None
            self._is_mock = True

    async def transcribe(self, pcm_bytes: bytes, wav_bytes: Optional[bytes] = None) -> STTOutput:
        with ResourceTracker() as tracker:
            if not self._is_mock and self.engine is not None:
                import numpy as np

                # Convert raw PCM int16 buffer to float32 [-1.0, 1.0]
                audio_f32 = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                res = self.engine.transcribe(audio_f32, language="en")
                transcript = res.text.strip()
            else:
                await asyncio.sleep(0.025)  # ~25ms edge simulation
                transcript = "fallback mock transcript"

        return STTOutput(
            transcript=transcript,
            latency_ms=round(tracker.elapsed_ms, 2),
            ram_mb=round(tracker.ram_after, 2),
            vram_mb=round(tracker.vram_after, 2),
            emotion=None,
            is_fallback=self._is_mock,
        )

    async def teardown(self) -> None:
        self.engine = None
        gc.collect()


def get_provider_instance(name: str) -> BaseBenchmarkSTTProvider:
    """Factory creating provider instance by name."""
    mapping = {
        "deepgram_nova3": DeepgramNova3BenchmarkProvider,
        "sensevoice_small": SenseVoiceSmallBenchmarkProvider,
        "moonshine_base": MoonshineBaseBenchmarkProvider,
        "faster_whisper_turbo": FasterWhisperTurboBenchmarkProvider,
        "cactus_whistle": CactusWhistleBenchmarkProvider,
    }
    if name not in mapping:
        raise ValueError(f"Unknown provider '{name}'. Valid providers: {list(mapping.keys())}")
    return mapping[name]()
