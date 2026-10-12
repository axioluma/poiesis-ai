"""
Unit tests for HuggingFaceModelManager (Phase 5).
Verifies model catalog, GPU VRAM fit check, and Modelfile generation.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from poiesis.llm.huggingface import HuggingFaceModelManager, RECOMMENDED_MODELS


def test_recommended_models_catalog():
    """Verify that recommended models contain essential 1.5B - 3B entries."""
    assert "qwen2.5-1.5b" in RECOMMENDED_MODELS
    assert "qwen2.5-3b" in RECOMMENDED_MODELS
    assert "llama-3.2-3b" in RECOMMENDED_MODELS
    assert "smollm2-1.7b" in RECOMMENDED_MODELS

    for key, model in RECOMMENDED_MODELS.items():
        assert model.quantization == "Q4_K_M"
        assert model.file_size_gb < 2.5
        assert model.required_vram_mb < 3000
        assert model.fits_6gb_gpu is True


def test_gpu_info_detection():
    """Verify GPU detection works and reports VRAM."""
    manager = HuggingFaceModelManager()
    gpu_info = manager.get_gpu_info()
    assert isinstance(gpu_info.available, bool)
    if gpu_info.available:
        assert gpu_info.total_vram_mb > 0
        assert gpu_info.device_name is not None


def test_list_models_fits_gpu(tmp_path: Path):
    """Verify list_models reports fit status for all models."""
    manager = HuggingFaceModelManager(models_dir=tmp_path)
    models = manager.list_models()
    assert len(models) == len(RECOMMENDED_MODELS)
    for m in models:
        assert "fits_your_gpu" in m
        assert "is_downloaded" in m
        assert m["is_downloaded"] is False


def test_create_ollama_modelfile(tmp_path: Path):
    """Verify Modelfile creation outputs 100% GPU offload configuration."""
    manager = HuggingFaceModelManager(models_dir=tmp_path)
    mock_gguf = tmp_path / "test-model.gguf"
    mock_gguf.write_text("fake gguf content")

    modelfile = manager.create_ollama_modelfile(
        model_name="test-qwen",
        gguf_path=mock_gguf,
        context_length=8192,
        system_prompt="You are a helpful assistant.",
    )

    assert modelfile.exists()
    content = modelfile.read_text(encoding="utf-8")
    assert f"FROM {mock_gguf.resolve()}" in content
    assert "PARAMETER num_gpu 99" in content
    assert "PARAMETER num_ctx 8192" in content
    assert 'SYSTEM """You are a helpful assistant."""' in content


@patch("huggingface_hub.hf_hub_download")
def test_download_model_invokes_hf_hub(mock_download: MagicMock, tmp_path: Path):
    """Verify download_model delegates to huggingface_hub on demand."""
    mock_download.return_value = str(tmp_path / "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf")
    manager = HuggingFaceModelManager(models_dir=tmp_path)

    res = manager.download_model("qwen2.5-1.5b")
    assert res == tmp_path / "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf"
    mock_download.assert_called_once_with(
        repo_id="bartowski/Qwen2.5-1.5B-Instruct-GGUF",
        filename="Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
        local_dir=str(tmp_path),
        local_dir_use_symlinks=False,
    )


def test_download_unknown_model_raises_value_error(tmp_path: Path):
    """Verify unknown model keys raise ValueError."""
    manager = HuggingFaceModelManager(models_dir=tmp_path)
    with pytest.raises(ValueError, match="Unknown model key"):
        manager.download_model("unknown-nonexistent-model")
