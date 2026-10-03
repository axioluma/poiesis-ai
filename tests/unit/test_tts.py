"""
Unit tests for TTS providers (Deepgram Aura & Edge TTS) and TTS factory resolution.
"""
import pytest
import httpx
from poiesis.core.context import ExecutionContext
from poiesis.core.exceptions import OperationCancelled
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.tts.deepgram import DeepgramTTSProvider
from poiesis.voice.tts.edge import EdgeTTSProvider
from poiesis.voice.tts.factory import TTSFactory, get_tts_provider


def test_base_tts_provider_is_abstract():
    """Verify BaseTTSProvider cannot be instantiated directly."""
    with pytest.raises(TypeError):
        BaseTTSProvider()


@pytest.mark.asyncio
async def test_deepgram_tts_synthesize_and_stream():
    """Verify DeepgramTTSProvider synthesizes audio stream using mock transport."""
    dummy_pcm = b"\x01\x02" * 512

    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Token test_dg_key"
        assert b"Hello world" in request.content
        return httpx.Response(200, content=dummy_pcm)

    transport = httpx.MockTransport(mock_handler)
    provider = DeepgramTTSProvider(api_key="test_dg_key", transport=transport)

    audio_bytes = await provider.synthesize("Hello world")
    assert audio_bytes == dummy_pcm


@pytest.mark.asyncio
async def test_deepgram_tts_strips_wav_header():
    """Verify DeepgramTTSProvider strips 44-byte RIFF/WAV header from incoming stream."""
    wav_header = b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
    pcm_payload = b"\x05\x00\x0a\x00" * 256  # 1024 bytes
    mock_wav = wav_header + pcm_payload

    transport = httpx.MockTransport(lambda req: httpx.Response(200, content=mock_wav))
    provider = DeepgramTTSProvider(api_key="test_dg_key", transport=transport)

    audio_bytes = await provider.synthesize("Test audio")
    assert not audio_bytes.startswith(b"RIFF")
    assert audio_bytes == pcm_payload


@pytest.mark.asyncio
async def test_deepgram_tts_cancellation_on_barge_in():
    """Verify TTS synthesis halts immediately when context is cancelled."""
    transport = httpx.MockTransport(lambda req: httpx.Response(200, content=b"\x00" * 2048))
    provider = DeepgramTTSProvider(api_key="test_dg_key", transport=transport)

    ctx = ExecutionContext()
    ctx.cancellation_token.cancel()  # Barge-in simulated

    with pytest.raises(OperationCancelled):
        async for _ in provider.stream_synthesize("Stop speaking", context=ctx):
            pass


def test_tts_factory_resolution():
    """Verify TTSFactory resolves deepgram and edge providers cleanly."""
    factory = TTSFactory()

    edge_provider = factory.get_provider("edge")
    assert isinstance(edge_provider, EdgeTTSProvider)

    deepgram_provider = factory.get_provider("deepgram")
    assert isinstance(deepgram_provider, DeepgramTTSProvider)

    # Convenience getter resolves valid configured provider
    default_provider = get_tts_provider()
    assert isinstance(default_provider, (DeepgramTTSProvider, EdgeTTSProvider))


def test_edge_tts_voice_resolution():
    """Verify EdgeTTSProvider maps Deepgram voices and falls back cleanly."""
    provider = EdgeTTSProvider(default_voice="en-US-JennyNeural")

    # Deepgram Aura mappings
    assert provider._resolve_voice("aura-asteria-en") == "en-US-JennyNeural"
    assert provider._resolve_voice("aura-luna-en") == "en-US-AnaNeural"
    assert provider._resolve_voice("aura-orion-en") == "en-US-GuyNeural"

    # Valid Edge Neural voice preservation
    assert provider._resolve_voice("en-GB-SoniaNeural") == "en-GB-SoniaNeural"

    # Fallback on unknown voice or None
    assert provider._resolve_voice("invalid-voice-name") == "en-US-JennyNeural"
    assert provider._resolve_voice(None) == "en-US-JennyNeural"


def test_tts_factory_unknown_provider_raises():
    """Verify requesting an unsupported TTS provider raises ValueError."""
    factory = TTSFactory()
    with pytest.raises(ValueError, match="Unknown TTS provider"):
        factory.get_provider("unsupported_vendor")
