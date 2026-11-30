"""
End-to-end streaming voice pipeline orchestrating:
Microphone -> Silero VAD -> Deepgram STT -> LLM/Agent -> Streaming Sentence Chunking -> TTS -> Speaker.
Implements instant barge-in cancellation and TTFA (< 800 ms) performance tracking.
"""
import asyncio
from datetime import datetime, timezone
import re
import time
from typing import Any, AsyncIterator, Callable, Optional
from uuid import uuid4
from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import (
    BargeIn,
    MetricsRecorded,
    SpeechEnded,
    SpeechStarted,
    SystemLog,
    TranscriptFinal,
    TranscriptPartial,
    TTSFinished,
    TTSStarted,
)
from poiesis.config import settings
from poiesis.classifier import FastInterruptDetector
from poiesis.classifier.schemas import FillerChoice
from poiesis.core.error_handler import (
    format_llm_provider_failure_message,
    format_llm_timeout_filler,
    format_network_failure_message,
    format_stt_failure_message,
    is_network_error,
    is_timeout_error,
    log_failure,
)
from poiesis.core.exceptions import OperationCancelled
from poiesis.core.message import Message, Role
from poiesis.llm.client import BaseLLMClient
from poiesis.observability.logging import get_logger
from poiesis.observability.metrics import TurnMetrics, get_metrics_collector
from poiesis.voice.aec import AcousticEchoCanceller
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.backchannel import BackchannelManager
from poiesis.voice.fillers import ContextualFillerManager
from poiesis.voice.ptt import TerminalPTTListener
from poiesis.voice.stt.base import BaseSTTProvider
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.turn import TurnCancellationManager
from poiesis.voice.vad.silero import SileroVAD
from poiesis.skins import SkinManager, get_skin_manager

logger = get_logger("voice.pipeline")

# Punctuation marks indicating natural sentence boundaries for streaming TTS
SENTENCE_SPLIT_REGEX = re.compile(r"([.!?\n]+)")


class VoicePipeline:
    """
    Coordinates real-time audio input, VAD gating, speech transcription,
    agent dispatch, and streaming voice playback.
    """

    def __init__(
        self,
        capture: AudioCapture,
        vad: SileroVAD,
        stt: BaseSTTProvider,
        playback: AudioPlayback,
        tts: BaseTTSProvider,
        llm: Optional[BaseLLMClient] = None,
        event_bus: Optional[EventBus] = None,
        message_handler: Optional[Callable[[str, ExecutionContext], AsyncIterator[str]]] = None,
        enable_barge_in: bool = True,
        enable_vocal_backchannels: bool = True,
        enable_contextual_fillers: bool = True,
        enable_aec: bool = True,
        session_id: Optional[str] = None,
        skin_manager: Optional[SkinManager] = None,
        debug: bool = False,
        ptt_mode: bool = False,
    ) -> None:
        self.capture = capture
        self.vad = vad
        self.stt = stt
        self.playback = playback
        self.tts = tts
        self.llm = llm
        self.event_bus = event_bus or EventBus()
        self.message_handler = message_handler
        self.enable_barge_in = enable_barge_in
        self.enable_vocal_backchannels = enable_vocal_backchannels
        self.enable_contextual_fillers = enable_contextual_fillers
        self.enable_aec = enable_aec
        self.session_id = session_id or str(uuid4())
        self.skin_manager = skin_manager or get_skin_manager()
        self.debug = debug
        self.ptt_mode = ptt_mode

        if hasattr(self.capture, "set_ptt_mode"):
            self.capture.set_ptt_mode(ptt_mode)

        # Turn cancellation and token manager (TASK-7.1)
        self.turn_manager = TurnCancellationManager()

        # Acoustic Echo Canceller setup (TASK-7.6)
        self.echo_canceller = AcousticEchoCanceller(
            sample_rate=self.capture.sample_rate,
            enabled=enable_aec,
        )
        self.playback.set_reference_callback(self.echo_canceller.feed_playback_reference)
        self.capture.set_echo_canceller(self.echo_canceller)

        # Human Vocal Backchannel Manager (TASK-7.2)
        self.backchannel = BackchannelManager(
            audio_playback=self.playback,
            enabled=enable_vocal_backchannels,
        )

        # Laya-Driven Contextual Thinking Fillers (TASK-7.3)
        self.filler_manager = ContextualFillerManager(
            playback=self.playback,
            backchannel=self.backchannel,
            tts=self.tts,
            enabled=enable_contextual_fillers,
            on_phrase_spoken=self._record_spoken_text,
        )

        self._active_context: Optional[ExecutionContext] = None
        self._is_running = False
        if hasattr(self.capture, "set_ptt_recording"):
            self.capture.set_ptt_recording(False)
        self._is_speaking_tts = False
        self._ptt_recording = False
        self._ptt_listener: Optional[TerminalPTTListener] = None
        self._pipeline_task: Optional[asyncio.Task] = None
        self._turn_task: Optional[asyncio.Task] = None
        self._speech_end_time: float = 0.0
        self._stt_retry_count: int = 0
        self._stt_timeout_task: Optional[asyncio.Task] = None
        self._spoken_text_history: list[str] = []
        self._last_playback_stop_time: float = 0.0
        self._interruption_evaluating: bool = False

        # Zero-latency exact phrase interrupt detector (<1ms) for barge-in
        self._interrupt_detector = FastInterruptDetector()

        # Subscribe to internal voice lifecycle events
        self.event_bus.subscribe(SpeechStarted, self._on_speech_started)
        self.event_bus.subscribe(SpeechEnded, self._on_speech_ended)
        self.event_bus.subscribe(TranscriptPartial, self._on_transcript_partial)
        self.event_bus.subscribe(TranscriptFinal, self._on_transcript_final)

    def _record_spoken_text(self, text: str) -> None:
        """Record a sentence or phrase spoken by the assistant for echo reflection matching."""
        if text and text.strip():
            self._spoken_text_history.append(text.strip())
            if len(self._spoken_text_history) > 10:
                self._spoken_text_history.pop(0)

    @property
    def active_spoken_text(self) -> str:
        """Combined text of recent sentences spoken by the assistant."""
        return " ".join(self._spoken_text_history)

    async def _on_speech_started(self, event: SpeechStarted) -> None:
        """Handle user speech onset. Triggers immediate barge-in if assistant is speaking and barge-in is enabled."""
        if hasattr(self.stt, "reset_utterance"):
            self.stt.reset_utterance()

        await self.event_bus.publish(
            SystemLog(
                level="info",
                source="vad",
                message="User speech onset detected",
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        )

        turn_id = event.turn_id or self.turn_manager.current_turn_id

        if not self.enable_barge_in:
            return

        is_assistant_active = (
            self.playback.is_playing_audio
            or self._is_speaking_tts
            or (time.perf_counter() - self._last_playback_stop_time < 0.6)
            or (self._active_context and not self._active_context.cancellation_token.is_cancelled)
        )
        if is_assistant_active:
            if self.ptt_mode:
                # In PTT mode, user explicitly pressed Spacebar: immediate interruption
                logger.info("PTT Barge-in triggered while assistant active", turn_id=turn_id)
                self.playback.stop()
                self._is_speaking_tts = False
                self._last_playback_stop_time = time.perf_counter()
                self.turn_manager.cancel_turn(turn_id)
                self.filler_manager.cancel_filler()
                if self._active_context:
                    self._active_context.cancellation_token.cancel()
                if self._turn_task and not self._turn_task.done():
                    self._turn_task.cancel()
                    self._turn_task = None
                await self.event_bus.publish(BargeIn(turn_id=turn_id))
            else:
                # Intelligent Speaker Guard: Speech detected while assistant is speaking.
                # Do NOT blindly stop playback on raw VAD (which is likely speaker echo bleed).
                # Instead, set evaluating flag and let STT determine if it's an interrupt word or user double-talk.
                logger.debug("Speech detected during assistant speech; evaluating for interruption", turn_id=turn_id)
                self._interruption_evaluating = True

    async def _on_speech_ended(self, event: SpeechEnded) -> None:
        """Record timestamp when user stops speaking and initiate STT timeout monitor."""
        self._speech_end_time = time.perf_counter()
        logger.debug("Speech ended marker recorded for TTFA profiling")

        await self.event_bus.publish(
            SystemLog(
                level="info",
                source="vad",
                message="User speech ended (silence detected)",
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        )

        # Cancel any previous STT timeout monitor
        if self._stt_timeout_task and not self._stt_timeout_task.done():
            self._stt_timeout_task.cancel()

        self._stt_timeout_task = asyncio.create_task(self._monitor_stt_timeout(self._speech_end_time))

    async def _monitor_stt_timeout(self, speech_end_ts: float) -> None:
        """Monitor for STT response; if missing after 3.5s, handle STT failure."""
        try:
            await asyncio.sleep(3.5)
            if self._speech_end_time == speech_end_ts and self._speech_end_time > 0:
                # If we were evaluating an interruption during assistant speech and it timed out,
                # it was just speaker echo bleed with no real user words — silently ignore.
                if self._interruption_evaluating:
                    logger.debug("STT timed out during echo evaluation, ignoring false alarm")
                    self._interruption_evaluating = False
                    self._speech_end_time = 0.0
                    return

                # In PTT mode, silence or empty audio cleanly resets to idle without spoken prompt
                if self.ptt_mode:
                    logger.debug("PTT utterance ended with no transcript, cleanly returning to idle")
                    self._speech_end_time = 0.0
                    return

                logger.warning("STT timed out with no transcript after speech ended")
                await self._handle_stt_failure()
        except asyncio.CancelledError:
            pass

    async def _handle_stt_failure(self) -> None:
        """Handle STT failure: retry once, then inform user naturally."""
        self._speech_end_time = 0.0
        self._stt_retry_count += 1
        if self._stt_retry_count >= 2:
            logger.info("STT failed repeatedly, informing user")
            self._stt_retry_count = 0
            ctx = ExecutionContext(session_id=self.session_id)
            self._active_context = ctx
            try:
                await self._speak_sentence(format_stt_failure_message(), ctx, is_first=True)
                while self.playback.is_playing_audio and not ctx.cancellation_token.is_cancelled:
                    await asyncio.sleep(0.05)
            except Exception as err:
                logger.error("Failed to speak STT failure prompt", error=str(err))
            finally:
                self._is_speaking_tts = False
                await self.event_bus.publish(TTSFinished())
                if self._active_context == ctx:
                    self._active_context = None
        else:
            logger.info("STT failure: retrying once silently before informing user")

    async def _on_transcript_partial(self, event: TranscriptPartial) -> None:
        """
        Handle interim streaming transcript.
        1. Instant barge-in check (<1ms) via FastInterruptDetector.
        2. Speculative read execution when prefix stabilizes and passes safety policy.
        """
        text = event.transcript.strip()
        if not text:
            return

        # 1. Zero-latency interrupt check (e.g. "stop", "wait", "cancel", "hold on")
        if self._interrupt_detector.check_interrupt(text):
            turn_id = self.turn_manager.current_turn_id
            logger.info("Fast interrupt matched on partial transcript: '%s'", text, turn_id=turn_id)
            if self.playback.is_playing_audio or self._is_speaking_tts:
                self.playback.stop()
                self._is_speaking_tts = False
                self._last_playback_stop_time = time.perf_counter()
            self.turn_manager.cancel_turn(turn_id)
            self.filler_manager.cancel_filler()
            self._interruption_evaluating = False
            if self._active_context:
                self._active_context.cancellation_token.cancel()
            if self._turn_task and not self._turn_task.done():
                self._turn_task.cancel()
                self._turn_task = None
            await self.event_bus.publish(BargeIn(turn_id=turn_id))
            return

        # 2. Check if we are currently evaluating speech while the assistant is speaking
        is_assistant_active = (
            self.playback.is_playing_audio
            or self._is_speaking_tts
            or (time.perf_counter() - self._last_playback_stop_time < 1.2)
        )
        if is_assistant_active or self._interruption_evaluating:
            # Check if this transcript is merely an echo reflection of the assistant's own spoken text
            if self._interrupt_detector.is_echo_reflection(text, self.active_spoken_text):
                logger.debug("Suppressed partial acoustic echo reflection", text=text)
                return

            # If user has spoken at least 2 distinct words that are NOT echo, trigger conversational barge-in
            if self.enable_barge_in:
                words = text.split()
                if len(words) >= 2:
                    turn_id = self.turn_manager.current_turn_id
                    logger.info("User spoke new request over assistant, triggering barge-in", text=text, turn_id=turn_id)
                    if self.playback.is_playing_audio or self._is_speaking_tts:
                        self.playback.stop()
                        self._is_speaking_tts = False
                        self._last_playback_stop_time = time.perf_counter()
                    self.turn_manager.cancel_turn(turn_id)
                    self.filler_manager.cancel_filler()
                    self._interruption_evaluating = False
                    if self._active_context:
                        self._active_context.cancellation_token.cancel()
                    if self._turn_task and not self._turn_task.done():
                        self._turn_task.cancel()
                        self._turn_task = None
                    await self.event_bus.publish(BargeIn(turn_id=turn_id))

    async def _on_transcript_final(self, event: TranscriptFinal) -> None:
        """Process finalized transcript from STT through agent and voice synthesis."""
        # Cancel pending STT timeout monitor since transcript arrived
        if self._stt_timeout_task and not self._stt_timeout_task.done():
            self._stt_timeout_task.cancel()
            self._stt_timeout_task = None

        text = event.transcript.strip()
        if not text:
            if not self.ptt_mode:
                await self._handle_stt_failure()
            return

        turn_id = event.turn_id or self.turn_manager.current_turn_id or self.turn_manager.new_turn()

        # 1. Check for fast interrupt command on final transcript ("stop", "wait", "cancel")
        if self._interrupt_detector.check_interrupt(text):
            logger.info("Fast interrupt matched on final transcript: '%s'", text, turn_id=turn_id)
            if self.playback.is_playing_audio or self._is_speaking_tts:
                self.playback.stop()
                self._is_speaking_tts = False
                self._last_playback_stop_time = time.perf_counter()
            self.turn_manager.cancel_turn(turn_id)
            self.filler_manager.cancel_filler()
            self._interruption_evaluating = False
            if self._active_context:
                self._active_context.cancellation_token.cancel()
            if self._turn_task and not self._turn_task.done():
                self._turn_task.cancel()
                self._turn_task = None
            await self.event_bus.publish(BargeIn(turn_id=turn_id))
            return

        # 2. Check if final transcript is an acoustic reflection of assistant speech
        is_assistant_active = (
            self.playback.is_playing_audio
            or self._is_speaking_tts
            or (time.perf_counter() - self._last_playback_stop_time < 1.2)
        )
        if (is_assistant_active or self._interruption_evaluating) and self.active_spoken_text:
            if self._interrupt_detector.is_echo_reflection(text, self.active_spoken_text):
                logger.info("Acoustic reflection filtered from STT, ignoring echo transcript", text=text)
                self._interruption_evaluating = False
                return

        self._interruption_evaluating = False

        # Stop any residual playback before starting the new turn
        if self.playback.is_playing_audio or self._is_speaking_tts:
            self.playback.stop()
            self._is_speaking_tts = False
            self._last_playback_stop_time = time.perf_counter()

        # Clear spoken text history for the fresh turn
        self._spoken_text_history.clear()

        # Valid transcript received, reset STT retry counter
        self._stt_retry_count = 0

        # Expire stale TTFA marker: if >5s have elapsed since speech_ended with no transcript,
        # that speech_ended was likely noise/false-trigger — don't report a bogus latency.
        _TTFA_EXPIRY_S = 5.0
        if self._speech_end_time > 0 and (time.perf_counter() - self._speech_end_time) > _TTFA_EXPIRY_S:
            logger.debug("TTFA marker expired (>5s since speech_ended, was likely noise)")
            self._speech_end_time = 0.0

        logger.info("Processing user utterance", text=text, turn_id=turn_id)
        await self.event_bus.publish(
            SystemLog(
                level="info",
                source="stt",
                message=f"Final transcript: \"{text}\"",
                timestamp=datetime.now(timezone.utc).isoformat(),
                turn_id=turn_id,
            )
        )
        # Cancel any prior active turn context and task cleanly
        self.turn_manager.cancel_turn()
        self.filler_manager.cancel_filler()
        if self._active_context:
            self._active_context.cancellation_token.cancel()
        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(self._turn_task), timeout=0.08)
            except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                pass

        # Register fresh turn token for current turn
        fresh_turn_id = self.turn_manager.new_turn()

        # Create fresh execution context for this turn
        ctx = ExecutionContext(session_id=self.session_id, request_id=fresh_turn_id)
        ctx.metadata["turn_id"] = fresh_turn_id
        self._active_context = ctx

        # Reset audio playback cancellation for the new turn
        self.playback.reset()

        # Initialize TurnMetrics tracker (TASK-047)
        metrics = TurnMetrics(
            turn_id=fresh_turn_id,
            session_id=ctx.session_id,
            agent=ctx.current_agent,
            skin=ctx.current_skin,
        )
        if self._speech_end_time > 0:
            metrics.mark_vad_ended(self._speech_end_time)
        metrics.mark_stt_final(time.perf_counter())

        self._turn_task = asyncio.create_task(self._process_turn(text, ctx, metrics=metrics))

    async def _process_turn(
        self,
        user_text: str,
        context: ExecutionContext,
        metrics: Optional[TurnMetrics] = None,
    ) -> None:
        """Execute agent/LLM reasoning and stream synthesized audio back to user."""
        turn_metrics = metrics or TurnMetrics(
            turn_id=context.request_id,
            session_id=context.session_id,
            agent=context.current_agent,
            skin=context.current_skin,
        )
        try:
            turn_metrics.mark_llm_start()
            # 1. Obtain stream of response text tokens
            if self.message_handler:
                token_stream = self.message_handler(user_text, context)
            elif self.llm:
                msg = Message(role=Role.USER, content=user_text)
                token_stream = self.llm.stream([msg], context=context)
            else:
                logger.warning("No message handler or LLM configured for voice pipeline")
                return

            sentence_queue: asyncio.Queue[Optional[str]] = asyncio.Queue()

            async def token_collector() -> None:
                sentence_buffer = ""
                try:
                    stream_iter = token_stream.__aiter__()
                    # Wait up to 10.0s for the first token
                    try:
                        first_chunk = await asyncio.wait_for(stream_iter.__anext__(), timeout=10.0)
                        turn_metrics.mark_llm_first_token()
                        self.filler_manager.cancel_filler()
                        sentence_buffer += first_chunk
                    except asyncio.TimeoutError:
                        logger.warning("LLM token arrival exceeded 10s, emitting filler and retrying")
                        await self._speak_sentence(format_llm_timeout_filler(), context)
                        # Re-obtain token stream and retry
                        if self.message_handler:
                            retry_stream = self.message_handler(user_text, context)
                        elif self.llm:
                            retry_stream = self.llm.stream([Message(role=Role.USER, content=user_text)], context=context)
                        else:
                            return
                        stream_iter = retry_stream.__aiter__()
                        first_chunk = await asyncio.wait_for(stream_iter.__anext__(), timeout=15.0)
                        turn_metrics.mark_llm_first_token()
                        self.filler_manager.cancel_filler()
                        sentence_buffer += first_chunk

                    # Stream remaining tokens
                    async for token in stream_iter:
                        turn_id = context.metadata.get("turn_id")
                        if self.turn_manager.is_cancelled(turn_id) or context.cancellation_token.is_cancelled:
                            self.filler_manager.cancel_filler()
                            break

                        turn_metrics.mark_llm_first_token()
                        sentence_buffer += token
                        parts = SENTENCE_SPLIT_REGEX.split(sentence_buffer)
                        if len(parts) > 1:
                            complete_sentence = parts[0] + parts[1]
                            sentence_buffer = "".join(parts[2:])
                            if complete_sentence.strip() and any(c.isalnum() for c in complete_sentence):
                                await sentence_queue.put(complete_sentence.strip())

                    if sentence_buffer.strip() and any(c.isalnum() for c in sentence_buffer) and not context.cancellation_token.is_cancelled:
                        await sentence_queue.put(sentence_buffer.strip())
                except StopAsyncIteration:
                    if sentence_buffer.strip() and any(c.isalnum() for c in sentence_buffer) and not context.cancellation_token.is_cancelled:
                        await sentence_queue.put(sentence_buffer.strip())
                except (asyncio.CancelledError, OperationCancelled):
                    pass
                except Exception as stream_err:
                    log_failure(logger, "Error in token stream", exc=stream_err)
                    await sentence_queue.put(stream_err)
                    return
                finally:
                    await sentence_queue.put(None)

            # Bounded audio chunk queue for pipelined look-ahead synthesis (TASK-8.2)
            # Tuple structure: (msg_type, payload)
            # msg_type: "sentence_start" | "chunk" | "sentence_end" | "error" | "done"
            audio_queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue(maxsize=25)

            async def tts_synthesizer_worker() -> None:
                """
                Consumes sentences from sentence_queue as they are chunked from LLM token stream.
                Synthesizes audio chunks and feeds them into the bounded audio_queue.
                Provides 1-sentence look-ahead synthesis: starts synthesizing sentence N+1 while
                sentence N is being played by the speaker, with strict backpressure to prevent overload (TASK-8.2).
                """
                try:
                    sentence_idx = 0
                    while True:
                        item = await sentence_queue.get()
                        if item is None or context.cancellation_token.is_cancelled:
                            break
                        if isinstance(item, Exception):
                            await audio_queue.put(("error", item))
                            return

                        sentence = item
                        if not sentence.strip():
                            continue

                        await audio_queue.put(("sentence_start", sentence))

                        voice_id = None
                        skin_name = context.current_agent.capitalize()
                        if self.skin_manager:
                            skin = self.skin_manager.get_skin(context.current_skin) or self.skin_manager.get_active_skin(context.current_agent)
                            if skin:
                                voice_id = skin.voice_id
                                skin_name = skin.name

                        await self.event_bus.publish(
                            SystemLog(
                                level="info",
                                source="tts",
                                message=f"Synthesizing ({skin_name}): \"{sentence[:60]}\"",
                                details={"voice_id": voice_id, "skin": skin_name},
                                timestamp=datetime.now(timezone.utc).isoformat(),
                            )
                        )

                        self._record_spoken_text(sentence)

                        try:
                            try:
                                tts_iter = self.tts.stream_synthesize(sentence, voice_id=voice_id, context=context)
                            except TypeError:
                                tts_iter = self.tts.stream_synthesize(sentence, context=context)

                            async for chunk in tts_iter:
                                if context.cancellation_token.is_cancelled:
                                    break
                                await audio_queue.put(("chunk", (sentence_idx, chunk)))

                            await audio_queue.put(("sentence_end", sentence_idx))
                            sentence_idx += 1
                        except (asyncio.CancelledError, OperationCancelled):
                            raise
                        except Exception as synth_err:
                            logger.error("TTS synthesis error on sentence", sentence=sentence[:60], error=str(synth_err))
                            await audio_queue.put(("error", synth_err))
                            return
                except (asyncio.CancelledError, OperationCancelled):
                    pass
                finally:
                    await audio_queue.put(("done", None))

            collector_task = asyncio.create_task(token_collector())
            synth_task = asyncio.create_task(tts_synthesizer_worker())

            first_chunk_played = False
            spoken_sentences: list[str] = []
            turn_metrics.mark_tts_start()

            try:
                while True:
                    msg_type, payload = await audio_queue.get()
                    if msg_type == "done" or context.cancellation_token.is_cancelled:
                        break
                    if msg_type == "error":
                        raise payload

                    if msg_type == "sentence_start":
                        sentence = payload
                        spoken_sentences.append(sentence)
                        if not self._is_speaking_tts:
                            self._is_speaking_tts = True
                            await self.event_bus.publish(TTSStarted(text=sentence))

                    elif msg_type == "chunk":
                        _sent_idx, audio_chunk = payload
                        if context.cancellation_token.is_cancelled:
                            break

                        turn_metrics.mark_tts_first_audio()
                        turn_metrics.audio_bytes_played += len(audio_chunk)

                        if not first_chunk_played and self._speech_end_time > 0:
                            ttfa_ms = (time.perf_counter() - self._speech_end_time) * 1000
                            logger.info("✨ TTFA (Time to First Audio)", latency_ms=round(ttfa_ms, 1))
                            self._speech_end_time = 0.0
                            first_chunk_played = True

                        await self.playback.write(audio_chunk)

                    elif msg_type == "sentence_end":
                        turn_metrics.sentence_count += 1

                # Wait for playback to finish outputting buffered audio
                while self.playback.is_playing_audio and not context.cancellation_token.is_cancelled:
                    await asyncio.sleep(0.05)
                self._last_playback_stop_time = time.perf_counter()
            finally:
                if not collector_task.done():
                    collector_task.cancel()
                    try:
                        await collector_task
                    except (asyncio.CancelledError, OperationCancelled):
                        pass
                if not synth_task.done():
                    synth_task.cancel()
                    try:
                        await synth_task
                    except (asyncio.CancelledError, OperationCancelled):
                        pass

        except OperationCancelled:
            logger.info("Voice turn cancelled cleanly (barge-in or abort)", request_id=context.request_id)
        except Exception as exc:
            log_failure(logger, "Error during voice turn processing", exc=exc)
            if not context.cancellation_token.is_cancelled:
                if is_network_error(exc):
                    err_msg = format_network_failure_message()
                elif is_timeout_error(exc):
                    err_msg = format_llm_provider_failure_message()
                else:
                    err_msg = format_llm_provider_failure_message()

                try:
                    await self._speak_sentence(err_msg, context, is_first=True)
                    while self.playback.is_playing_audio and not context.cancellation_token.is_cancelled:
                        await asyncio.sleep(0.05)
                    self._last_playback_stop_time = time.perf_counter()
                except Exception as speak_err:
                    logger.error("Failed to speak failure response", error=str(speak_err))
        finally:
            self._is_speaking_tts = False
            self._last_playback_stop_time = time.perf_counter()
            await self.event_bus.publish(TTSFinished())
            if self._active_context == context:
                self._active_context = None

            # Finalize turn metrics, log structured entry, and publish MetricsRecorded (TASK-047)
            turn_metrics.mark_turn_complete()
            turn_metrics.prompt_tokens = context.prompt_tokens
            turn_metrics.completion_tokens = context.completion_tokens
            turn_metrics.total_tokens = context.total_tokens
            if "tool_timings" in context.metadata:
                turn_metrics.tool_execution_ms.update(context.metadata["tool_timings"])

            turn_metrics.log_metrics()
            get_metrics_collector().record(turn_metrics)
            await self.event_bus.publish(
                MetricsRecorded(
                    turn_id=turn_metrics.turn_id,
                    session_id=turn_metrics.session_id,
                    ttfa_ms=turn_metrics.ttfa_ms,
                    stt_latency_ms=turn_metrics.stt_latency_ms,
                    llm_ttft_ms=turn_metrics.llm_ttft_ms,
                    tts_latency_ms=turn_metrics.tts_latency_ms,
                    full_response_ms=turn_metrics.full_response_ms,
                    metrics=turn_metrics.to_dict(),
                )
            )

            if self.debug:
                full_reply = " ".join(spoken_sentences)
                self._print_debug_turn_summary(user_text, full_reply, context, turn_metrics)

    async def _speak_sentence(
        self,
        sentence: str,
        context: ExecutionContext,
        is_first: bool = False,
        metrics: Optional[TurnMetrics] = None,
    ) -> None:
        """Stream sentence audio through TTS provider into playback speaker buffer."""
        if context.cancellation_token.is_cancelled:
            return

        self.playback.reset()

        if not self._is_speaking_tts:
            self._is_speaking_tts = True
            await self.event_bus.publish(TTSStarted(text=sentence))
        else:
            await self.event_bus.publish(TTSStarted(text=sentence))

        voice_id = None
        skin_name = context.current_agent.capitalize()
        if self.skin_manager:
            skin = self.skin_manager.get_skin(context.current_skin) or self.skin_manager.get_active_skin(context.current_agent)
            if skin:
                voice_id = skin.voice_id
                skin_name = skin.name

        await self.event_bus.publish(
            SystemLog(
                level="info",
                source="tts",
                message=f"Synthesizing ({skin_name}): \"{sentence[:60]}\"",
                details={"voice_id": voice_id, "skin": skin_name},
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        )

        if metrics:
            metrics.mark_tts_start()

        self._record_spoken_text(sentence)

        try:
            try:
                tts_iter = self.tts.stream_synthesize(sentence, voice_id=voice_id, context=context)
            except TypeError:
                tts_iter = self.tts.stream_synthesize(sentence, context=context)

            async for audio_chunk in tts_iter:
                if context.cancellation_token.is_cancelled:
                    break

                if metrics:
                    metrics.mark_tts_first_audio()
                    metrics.audio_bytes_played += len(audio_chunk)

                if is_first and self._speech_end_time > 0:
                    ttfa_ms = (time.perf_counter() - self._speech_end_time) * 1000
                    logger.info("✨ TTFA (Time to First Audio)", latency_ms=round(ttfa_ms, 1))
                    self._speech_end_time = 0.0  # Reset marker
                    is_first = False

                await self.playback.write(audio_chunk)

            if metrics:
                metrics.sentence_count += 1

        except OperationCancelled:
            self.playback.stop()
            self._is_speaking_tts = False
            self._last_playback_stop_time = time.perf_counter()
            raise

    async def start(self) -> None:
        """Start mic capture, VAD loop, speaker, and STT connection."""
        if self._is_running:
            return

        self._is_running = True
        await self.capture.start()
        await self.playback.start()
        await self.stt.connect()

        if self.ptt_mode:
            try:
                loop = asyncio.get_running_loop()
                self._ptt_listener = TerminalPTTListener(
                    on_start=lambda: asyncio.run_coroutine_threadsafe(self.start_ptt_recording(), loop),
                    on_stop=lambda: asyncio.run_coroutine_threadsafe(self.stop_ptt_recording(), loop),
                )
                self._ptt_listener.start()
            except Exception as ptt_err:
                logger.warning("Terminal PTT listener could not start", error=str(ptt_err))

        self._pipeline_task = asyncio.create_task(self._audio_loop())
        logger.info("Voice pipeline started successfully", ptt_mode=self.ptt_mode)

    async def start_ptt_recording(self) -> None:
        """Begin recording user speech in Push-to-Talk mode."""
        if not self._is_running or self._ptt_recording:
            return

        turn_id = self.turn_manager.new_turn()

        # Instant barge-in: stop any active assistant speech/generation immediately
        if self.playback.is_playing_audio or self._is_speaking_tts:
            self.playback.stop()
            self._is_speaking_tts = False
            self.turn_manager.cancel_turn(turn_id)
            self.filler_manager.cancel_filler()
            if self._active_context:
                self._active_context.cancellation_token.cancel()
            if self._turn_task and not self._turn_task.done():
                self._turn_task.cancel()
                self._turn_task = None

        self._ptt_recording = True
        if hasattr(self.capture, "set_ptt_recording"):
            self.capture.set_ptt_recording(True)
        self._speech_end_time = 0.0
        if hasattr(self.stt, "reset_utterance"):
            self.stt.reset_utterance()
        logger.info("PTT: Recording started (holding Spacebar)", turn_id=turn_id)
        await self.event_bus.publish(SpeechStarted(turn_id=turn_id))

    async def stop_ptt_recording(self) -> None:
        """End recording user speech in Push-to-Talk mode and finalize transcription."""
        if not self._ptt_recording:
            return

        self._ptt_recording = False
        if hasattr(self.capture, "set_ptt_recording"):
            self.capture.set_ptt_recording(False)
        self._speech_end_time = time.perf_counter()
        turn_id = self.turn_manager.current_turn_id
        logger.info("PTT: Recording stopped (Spacebar released), finalizing STT", turn_id=turn_id)
        await self.event_bus.publish(SpeechEnded(turn_id=turn_id))
        await self.stt.finalize()

    async def _audio_loop(self) -> None:
        """Pumps microphone chunks into VAD and forwards active speech to STT."""
        try:
            async for chunk in self.capture.stream():
                if not self._is_running:
                    break

                # Push-to-Talk mode: bypass VAD entirely and forward frames only while PTT button is held
                if self.ptt_mode:
                    if self._ptt_recording:
                        await self.stt.send_audio(chunk)
                    continue

                # Echo guard: when barge-in is disabled, suppress mic processing while assistant is actively speaking/playing
                if not self.enable_barge_in and (self.playback.is_playing_audio or self._is_speaking_tts):
                    continue

                # 1. Process frame with VAD
                transition = await self.vad.process_chunk(chunk)

                # 2. If speaking or speech onset, forward frames to Deepgram STT
                if self.vad.is_speaking:
                    if transition == "speech_started":
                        turn_id = self.turn_manager.new_turn()
                        await self.event_bus.publish(SpeechStarted(turn_id=turn_id))
                        # Prepend buffered pre-speech audio frames
                        for pre_chunk in self.vad.get_pre_speech_buffer():
                            await self.stt.send_audio(pre_chunk)

                    await self.stt.send_audio(chunk)
                elif transition == "speech_ended":
                    # Speech stopped: finalize STT to emit final transcript & reset VAD recurrent state
                    turn_id = self.turn_manager.current_turn_id
                    await self.event_bus.publish(SpeechEnded(turn_id=turn_id))
                    await self.stt.finalize()
                    self.vad.reset_state()

        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.error("Error in audio capture loop", error=str(exc))


    async def speak_notification(self, text: str) -> None:
        """
        Speak a proactive notification (TASK-038).
        If user is currently speaking, waits until they finish before playing speech.
        """
        if not text or not self._is_running:
            return

        # Queue / wait until user stops speaking
        while self.vad.is_speaking and self._is_running:
            await asyncio.sleep(0.2)

        ctx = ExecutionContext(session_id=self.session_id)
        try:
            await self._speak_sentence(text, context=ctx, is_first=True)
            while self.playback.is_playing_audio and self._is_running:
                await asyncio.sleep(0.05)
        except Exception as exc:
            logger.error("Error speaking notification", error=str(exc))
        finally:
            self._is_speaking_tts = False
            await self.event_bus.publish(TTSFinished())

    async def stop(self) -> None:
        """Stop all audio streams, disconnect STT, and cancel active pipeline loops."""
        self._is_running = False
        if hasattr(self.capture, "set_ptt_recording"):
            self.capture.set_ptt_recording(False)
        if self._ptt_listener is not None:
            try:
                self._ptt_listener.stop()
            except Exception:
                pass
            self._ptt_listener = None

        self.filler_manager.cancel_filler()
        self.turn_manager.clear()
        self.echo_canceller.reset()

        if self._turn_task and not self._turn_task.done():
            self._turn_task.cancel()
            self._turn_task = None

        if self._pipeline_task:
            self._pipeline_task.cancel()
            self._pipeline_task = None

        await self.capture.stop()
        await self.playback.close()
        await self.stt.disconnect()
        logger.info("Voice pipeline stopped")

    def _print_debug_turn_summary(
        self,
        user_text: str,
        reply_text: str,
        context: ExecutionContext,
        turn_metrics: TurnMetrics,
    ) -> None:
        """Render a clean, structured turn summary card to stdout in debug mode."""
        # 1. Resolve classification
        laya_decision = context.metadata.get("laya_decision")
        if laya_decision:
            if hasattr(laya_decision, "route"):
                route_str = laya_decision.route.value if hasattr(laya_decision.route, "value") else str(laya_decision.route)
                action_str = laya_decision.action.value if hasattr(laya_decision.action, "value") else str(laya_decision.action)
                conf = round(float(getattr(laya_decision, "route_confidence", 1.0)), 2)
            elif hasattr(laya_decision, "intent"):
                route_str = laya_decision.intent.value if hasattr(laya_decision.intent, "value") else str(laya_decision.intent)
                action_obj = getattr(laya_decision, "action", "general")
                action_str = action_obj.value if hasattr(action_obj, "value") else str(action_obj)
                conf = round(float(getattr(laya_decision, "confidence", 1.0)), 2)
            else:
                route_str = "DIRECT_RESPONSE"
                action_str = "general"
                conf = 1.0
            class_str = f"{route_str} → {action_str} (conf: {conf})"
        else:
            class_str = "DIRECT_RESPONSE (Heuristic fallback)"

        # 2. Resolve Agent & Skin
        agent = context.current_agent.capitalize()
        skin = context.current_skin.capitalize()
        agent_display = f"{skin} ({agent})" if skin.lower() != agent.lower() else agent

        # 3. Resolve Tools
        tools_dict = context.metadata.get("tool_timings", {})
        if tools_dict:
            tools_str = ", ".join(f"{name} ({ms}ms)" for name, ms in tools_dict.items())
        else:
            tools_str = "None (Direct Voice Synthesis)"

        # 4. Latency
        ttfa_str = f"{turn_metrics.ttfa_ms:,.0f} ms" if turn_metrics.ttfa_ms else "N/A"
        total_str = f"{turn_metrics.full_response_ms:,.0f} ms" if turn_metrics.full_response_ms else "N/A"
        stt_str = f"{turn_metrics.stt_latency_ms:,.0f} ms" if turn_metrics.stt_latency_ms else "N/A"
        timing_str = f"TTFA: {ttfa_str} | Total: {total_str} | STT: {stt_str}"

        # 5. Tokens
        tokens_str = f"{context.total_tokens:,} total (Prompt: {context.prompt_tokens:,} | Completion: {context.completion_tokens:,})"

        # 6. Clean reply
        clean_reply = (reply_text or "").strip().replace("\n", " ")
        if len(clean_reply) > 120:
            clean_reply = clean_reply[:117] + "..."

        print("\n" + "─" * 72)
        print(f" 🎤 Query          : \"{user_text}\"")
        print(f" 🏷️  Classification : {class_str}")
        print(f" 🤖 Agent          : {agent_display}")
        print(f" 🛠️  Tools Called   : {tools_str}")
        print(f" 💬 Spoken Reply   : \"{clean_reply}\"")
        print(f" ⏱️  Timing         : {timing_str}")
        print(f" 🔢 Tokens         : {tokens_str}")
        print("─" * 72 + "\n", flush=True)
