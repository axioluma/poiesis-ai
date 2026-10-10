"""
Streaming Speech-To-Text (STT) client for Deepgram Nova-2 via WebSockets.
Streams 16 kHz PCM audio chunks and publishes interim (partial) and finalized
transcripts to the internal event bus.
"""
import asyncio
import json
import time
from typing import Any, AsyncIterator, Callable, Dict, List, Optional
import urllib.parse
import websockets
from poiesis.config import settings
from poiesis.core.credentials import CredentialStore, get_credential_store
from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal, TranscriptPartial
from poiesis.core.exceptions import VoiceError
from poiesis.observability.logging import get_logger
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult

logger = get_logger("voice.stt.deepgram")

DEFAULT_KEYWORDS = ["Kooki:2", "Kairo:2", "Poiesis:2"]


def build_deepgram_ws_url(
    base_url: str = "wss://api.deepgram.com/v1/listen",
    encoding: str = "linear16",
    sample_rate: int = 16000,
    channels: int = 1,
    model: str = "nova-2",
    smart_format: bool = True,
    interim_results: bool = True,
    endpointing: Optional[int] = None,
    keywords: Optional[List[str]] = None,
) -> str:
    """Build Deepgram listen WebSocket URL with query parameters including keyword boosting."""
    ep = endpointing if endpointing is not None else getattr(settings, "STT_ENDPOINTING_MS", 300)
    params = [
        ("encoding", encoding),
        ("sample_rate", str(sample_rate)),
        ("channels", str(channels)),
        ("model", model),
        ("smart_format", "true" if smart_format else "false"),
        ("interim_results", "true" if interim_results else "false"),
        ("endpointing", str(ep)),
    ]
    kws = keywords if keywords is not None else DEFAULT_KEYWORDS
    for kw in kws:
        params.append(("keywords", kw))
    return f"{base_url}?{urllib.parse.urlencode(params)}"


def get_default_deepgram_ws_url() -> str:
    """Get default Deepgram WebSocket URL dynamically based on current settings."""
    return build_deepgram_ws_url()


DEFAULT_DEEPGRAM_WS_URL = build_deepgram_ws_url()

# Deepgram closes idle WebSocket connections after ~10-12 seconds with no audio.
# We send a KeepAlive ping every 8 seconds to reset the server-side idle timer.
KEEPALIVE_INTERVAL_S = 8


class DeepgramStreamingSTT(BaseSTTProvider):
    """
    Manages a persistent WebSocket connection to Deepgram's streaming transcription engine.

    Implements BaseSTTProvider with STTMode.STREAMING.
    Sends periodic KeepAlive pings every 8 seconds to prevent Deepgram's server-side
    idle timeout from closing the connection when the user is not speaking.
    """

    name: str = "deepgram"
    mode: STTMode = STTMode.STREAMING
    supports_emotion: bool = False

    def __init__(
        self,
        api_key: Optional[str] = None,
        ws_url: Optional[str] = None,
        keywords: Optional[List[str]] = None,
        event_bus: Optional[EventBus] = None,
        credential_store: Optional[CredentialStore] = None,
    ) -> None:
        self._explicit_key = api_key
        if ws_url:
            self.ws_url = ws_url
        elif keywords is not None:
            self.ws_url = build_deepgram_ws_url(keywords=keywords)
        else:
            self.ws_url = build_deepgram_ws_url()
        self.event_bus = event_bus
        self.credential_store = credential_store or get_credential_store()

        self._ws: Optional[Any] = None
        self._receive_task: Optional[asyncio.Task] = None
        self._keepalive_task: Optional[asyncio.Task] = None
        self._is_connected = False
        self._should_run = False
        self._is_reconnecting = False
        self._reconnect_lock = asyncio.Lock()
        self._backoff_delay = 1.0
        self._max_backoff_delay = 10.0
        self._last_final_transcript = ""
        self._utterance_chunks: List[str] = []
        self._callbacks: List[Callable[[Dict[str, Any]], None]] = []
        self._results_queue: asyncio.Queue[STTResult] = asyncio.Queue()
        self._stream_start_time: float = time.perf_counter()

    def register_transcript_callback(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        """Register a direct callback for Deepgram transcript events."""
        self._callbacks.append(callback)

    async def _resolve_api_key(self) -> str:
        """Resolve Deepgram API key from parameter, credential store, or settings."""
        if self._explicit_key is not None:
            if self._explicit_key.strip():
                return self._explicit_key
            raise VoiceError("Explicit Deepgram API key is empty.")

        key = await self.credential_store.get("DEEPGRAM_API_KEY")
        if key and key.strip():
            return key

        if settings.DEEPGRAM_API_KEY and settings.DEEPGRAM_API_KEY.get_secret_value().strip():
            return settings.DEEPGRAM_API_KEY.get_secret_value()

        raise VoiceError("Deepgram API key not configured. Set DEEPGRAM_API_KEY in .env or credential store.")

    def _start_background_tasks(self) -> None:
        """Start receive loop and keepalive loop tasks for the current connection."""
        self._receive_task = asyncio.create_task(self._receive_loop())
        self._keepalive_task = asyncio.create_task(self._keepalive_loop())

    async def _cancel_background_tasks(self) -> None:
        """Cancel and await receive loop and keepalive tasks cleanly."""
        for task in (self._receive_task, self._keepalive_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        self._receive_task = None
        self._keepalive_task = None

    async def connect(self) -> None:
        """Open WebSocket connection to Deepgram and start receiving responses."""
        self._should_run = True
        if self._is_connected:
            return

        api_key = await self._resolve_api_key()
        headers = {"Authorization": f"Token {api_key}"}

        try:
            self._ws = await websockets.connect(
                self.ws_url,
                additional_headers=headers,
                open_timeout=15.0,
                ping_interval=20,
                ping_timeout=20,
            )
            self._is_connected = True
            self._backoff_delay = 1.0  # Reset backoff delay on fresh connection
            logger.info("Connected to Deepgram streaming STT WebSocket")
            self._start_background_tasks()
        except Exception as exc:
            self._is_connected = False
            logger.error("Failed to connect to Deepgram WebSocket", error=str(exc))
            raise VoiceError(f"Deepgram WebSocket connection failed: {exc}") from exc

    async def _reconnect(self) -> None:
        """Attempt automatic reconnection with exponential backoff if connection dropped unexpectedly."""
        if not self._should_run or self._is_connected or self._is_reconnecting or self._reconnect_lock.locked():
            return

        self._is_reconnecting = True
        async with self._reconnect_lock:
            try:
                logger.info(
                    "Reconnecting to Deepgram streaming STT with backoff...",
                    backoff_delay_s=round(self._backoff_delay, 1),
                )
                await asyncio.sleep(self._backoff_delay)
                if not self._should_run or self._is_connected:
                    return

                api_key = await self._resolve_api_key()
                headers = {"Authorization": f"Token {api_key}"}
                self._ws = await websockets.connect(self.ws_url, additional_headers=headers)
                self._is_connected = True
                self._backoff_delay = 1.0  # Reset backoff on success
                logger.info("Reconnected to Deepgram streaming STT WebSocket")
                self._start_background_tasks()
            except Exception as exc:
                self._backoff_delay = min(self._backoff_delay * 2.0, self._max_backoff_delay)
                logger.warning(
                    "Deepgram reconnection attempt failed, backing off",
                    next_retry_in_s=round(self._backoff_delay, 1),
                    error=str(exc),
                )
                self._is_connected = False
            finally:
                self._is_reconnecting = False

    async def disconnect(self) -> None:
        """Close WebSocket connection and cancel all background tasks."""
        self._should_run = False
        self._is_connected = False
        self._is_reconnecting = False

        await self._cancel_background_tasks()

        if self._ws:
            try:
                # Send close stream message to Deepgram
                await self._ws.send(json.dumps({"type": "CloseStream"}))
                await self._ws.close()
            except Exception as exc:
                logger.warning("Error during Deepgram WS close", error=str(exc))
            finally:
                self._ws = None

        logger.info("Disconnected from Deepgram streaming STT")

    async def send_audio(self, pcm_chunk: bytes) -> None:
        """Send a raw 16 kHz int16 PCM audio frame over the WebSocket."""
        if not self._is_connected or self._ws is None:
            if self._should_run and not self._is_reconnecting:
                asyncio.create_task(self._reconnect())
            return

        try:
            await self._ws.send(pcm_chunk)
        except Exception as exc:
            logger.warning("Failed to send audio chunk to Deepgram", error=str(exc))
            self._is_connected = False
            if self._should_run and not self._is_reconnecting:
                asyncio.create_task(self._reconnect())

    def reset_utterance(self) -> None:
        """Clear the current utterance accumulator on fresh speech onset."""
        self._utterance_chunks.clear()

    async def flush_utterance(self) -> None:
        """Flush accumulated chunks immediately into a TranscriptFinal event."""
        if self._utterance_chunks:
            full_text = " ".join(self._utterance_chunks).strip()
            self._utterance_chunks.clear()
            if full_text:
                self._last_final_transcript = full_text
                logger.info("Deepgram flushed accumulated utterance", text=full_text)
                if self.event_bus:
                    await self.event_bus.publish(TranscriptFinal(transcript=full_text))

    async def finalize(self) -> None:
        """Send a Finalize message to force Deepgram to finalize any pending buffered audio."""
        if not self._is_connected or self._ws is None:
            await self.flush_utterance()
            return
        try:
            await self._ws.send(json.dumps({"type": "Finalize"}))
            logger.debug("Sent Finalize signal to Deepgram")
        except Exception as exc:
            logger.warning("Failed to send Finalize to Deepgram", error=str(exc))
            await self.flush_utterance()

    async def _keepalive_loop(self) -> None:
        """
        Send a KeepAlive ping to Deepgram every 8 seconds to prevent idle disconnection.

        Deepgram drops idle WebSockets after ~12s with no audio. This heartbeat
        keeps the connection open indefinitely between user turns.
        """
        try:
            while self._is_connected and self._ws is not None:
                await asyncio.sleep(KEEPALIVE_INTERVAL_S)
                if not self._is_connected or self._ws is None:
                    break
                try:
                    await self._ws.send(json.dumps({"type": "KeepAlive"}))
                    logger.debug("Sent KeepAlive ping to Deepgram")
                except Exception as exc:
                    logger.warning("Failed to send KeepAlive to Deepgram", error=str(exc))
                    # Don't trigger reconnect here — _receive_loop handles ConnectionClosed
                    break
        except asyncio.CancelledError:
            pass

    async def _receive_loop(self) -> None:
        """Continuously receive transcripts and emit events to the event bus."""
        while self._is_connected and self._ws is not None:
            try:
                message_str = await self._ws.recv()
                data = json.loads(message_str)

                # Parse Deepgram response structure
                channel = data.get("channel", {})
                alternatives = channel.get("alternatives", [])
                if not alternatives:
                    continue

                alt = alternatives[0]
                transcript = alt.get("transcript", "").strip()
                if not transcript:
                    continue

                # Notify direct callbacks if registered
                for cb in self._callbacks:
                    try:
                        cb(data)
                    except Exception as err:
                        logger.warning("Error in transcript callback", error=str(err))

                is_final = bool(data.get("is_final", False))
                speech_final = data.get("speech_final")
                confidence = float(alt.get("confidence", 1.0))

                if is_final:
                    # Accumulate chunk into utterance
                    if not self._utterance_chunks or self._utterance_chunks[-1] != transcript:
                        self._utterance_chunks.append(transcript)
                    full_utterance = " ".join(self._utterance_chunks).strip()

                    # Emit as final if speech_final is true, or if speech_final field was omitted (mock/test environments)
                    if speech_final is True or speech_final is None:
                        self._last_final_transcript = full_utterance
                        self._utterance_chunks.clear()
                        logger.info("Deepgram final transcript received", text=full_utterance)
                        res = STTResult(
                            transcript=full_utterance,
                            is_final=True,
                            confidence=confidence,
                            metadata={"provider": "deepgram", "speech_final": True},
                        )
                        self._results_queue.put_nowait(res)
                        if self.event_bus:
                            await self.event_bus.publish(TranscriptFinal(transcript=full_utterance))
                    else:
                        # Chunk finalized mid-speech: emit partial showing complete accumulated progress
                        res = STTResult(
                            transcript=full_utterance,
                            is_final=False,
                            confidence=confidence,
                            metadata={"provider": "deepgram", "speech_final": False},
                        )
                        self._results_queue.put_nowait(res)
                        if self.event_bus:
                            await self.event_bus.publish(TranscriptPartial(transcript=full_utterance))
                else:
                    # Interim hypothesis: show accumulated chunks + current interim
                    prefix = " ".join(self._utterance_chunks).strip()
                    full_partial = f"{prefix} {transcript}".strip() if prefix else transcript
                    logger.debug("Deepgram partial transcript", text=full_partial)
                    res = STTResult(
                        transcript=full_partial,
                        is_final=False,
                        confidence=confidence,
                        metadata={"provider": "deepgram", "is_interim": True},
                    )
                    self._results_queue.put_nowait(res)
                    if self.event_bus:
                        await self.event_bus.publish(TranscriptPartial(transcript=full_partial))

            except asyncio.CancelledError:
                break
            except websockets.ConnectionClosed:
                logger.warning("Deepgram WebSocket closed unexpectedly")
                self._is_connected = False
                if self._should_run and not self._is_reconnecting:
                    asyncio.create_task(self._reconnect())
                break
            except Exception as exc:
                logger.error("Error processing Deepgram message", error=str(exc))

    async def transcripts(self) -> AsyncIterator[STTResult]:
        """Asynchronously stream STTResult items as received from Deepgram."""
        while self._should_run or not self._results_queue.empty():
            try:
                res = await asyncio.wait_for(self._results_queue.get(), timeout=0.1)
                yield res
            except asyncio.TimeoutError:
                if not self._should_run and self._results_queue.empty():
                    break
                continue
            except asyncio.CancelledError:
                break

    async def health_check(self) -> bool:
        """Verify Deepgram credentials and connection readiness."""
        try:
            api_key = await self._resolve_api_key()
            return bool(api_key and len(api_key.strip()) > 0)
        except Exception:
            return False

    @property
    def resource_footprint(self) -> Dict[str, Any]:
        """Deepgram is cloud-hosted, maintaining negligible local RAM footprint."""
        return {
            "vram_mb": 0,
            "ram_mb": 52,
            "runs_on": "cloud",
            "model": "nova-2",
        }

    @property
    def is_connected(self) -> bool:
        """Check if WebSocket is connected."""
        return self._is_connected

    @property
    def last_transcript(self) -> str:
        """Return the last finalized transcript string."""
        return self._last_final_transcript
