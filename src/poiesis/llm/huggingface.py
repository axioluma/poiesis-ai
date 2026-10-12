"""
Hugging Face Model Manager & Quantized GPU Runtime Support (Phase 5).

Provides:
- Catalog of curated fast models (1.5B - 3B) verified for 6 GB VRAM GPUs (e.g. RTX 4050).
- Hardware VRAM compatibility verification.
- On-demand GGUF checkpoint downloading via huggingface_hub.
- Zero-friction import into Ollama with 100% GPU offloading (num_gpu=99).
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from poiesis.observability.logging import get_logger

logger = get_logger("llm.huggingface")

DEFAULT_MODELS_DIR = Path("models/llm")


class RecommendedModel(BaseModel):
    key: str
    name: str
    repo_id: str
    filename: str
    quantization: str
    file_size_gb: float
    required_vram_mb: int
    estimated_speed_tokens_sec: int
    fits_6gb_gpu: bool = True
    description: str


RECOMMENDED_MODELS: Dict[str, RecommendedModel] = {
    "qwen2.5-1.5b": RecommendedModel(
        key="qwen2.5-1.5b",
        name="Qwen 2.5 1.5B Instruct",
        repo_id="bartowski/Qwen2.5-1.5B-Instruct-GGUF",
        filename="Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
        quantization="Q4_K_M",
        file_size_gb=1.05,
        required_vram_mb=1500,
        estimated_speed_tokens_sec=110,
        fits_6gb_gpu=True,
        description="Ultra-fast, lowest latency model with strong tool calling and multilingual capabilities.",
    ),
    "qwen2.5-3b": RecommendedModel(
        key="qwen2.5-3b",
        name="Qwen 2.5 3B Instruct",
        repo_id="bartowski/Qwen2.5-3B-Instruct-GGUF",
        filename="Qwen2.5-3B-Instruct-Q4_K_M.gguf",
        quantization="Q4_K_M",
        file_size_gb=1.93,
        required_vram_mb=2500,
        estimated_speed_tokens_sec=75,
        fits_6gb_gpu=True,
        description="Best-in-class reasoning and structured output for lightweight GPUs. Highly recommended.",
    ),
    "llama-3.2-3b": RecommendedModel(
        key="llama-3.2-3b",
        name="Llama 3.2 3B Instruct",
        repo_id="bartowski/Llama-3.2-3B-Instruct-GGUF",
        filename="Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        quantization="Q4_K_M",
        file_size_gb=2.02,
        required_vram_mb=2600,
        estimated_speed_tokens_sec=70,
        fits_6gb_gpu=True,
        description="Meta's high-quality conversational model tuned for instruction following.",
    ),
    "smollm2-1.7b": RecommendedModel(
        key="smollm2-1.7b",
        name="SmolLM2 1.7B Instruct",
        repo_id="bartowski/SmolLM2-1.7B-Instruct-GGUF",
        filename="SmolLM2-1.7B-Instruct-Q4_K_M.gguf",
        quantization="Q4_K_M",
        file_size_gb=1.06,
        required_vram_mb=1550,
        estimated_speed_tokens_sec=105,
        fits_6gb_gpu=True,
        description="Extremely efficient compact model with fast conversational turnaround.",
    ),
}


class GPUInfo(BaseModel):
    available: bool
    device_name: Optional[str] = None
    total_vram_mb: int = 0
    free_vram_mb: int = 0


class HuggingFaceModelManager:
    """Manages Hugging Face quantized models and local GPU deployment."""

    def __init__(self, models_dir: Optional[Path] = None) -> None:
        self.models_dir = models_dir or DEFAULT_MODELS_DIR

    def get_gpu_info(self) -> GPUInfo:
        """Detect GPU hardware availability and VRAM size."""
        try:
            import torch
            if torch.cuda.is_available():
                device_idx = 0
                props = torch.cuda.get_device_properties(device_idx)
                total_mb = int(props.total_memory / (1024 * 1024))
                allocated_mb = int(torch.cuda.memory_allocated(device_idx) / (1024 * 1024))
                return GPUInfo(
                    available=True,
                    device_name=props.name,
                    total_vram_mb=total_mb,
                    free_vram_mb=total_mb - allocated_mb,
                )
        except Exception as e:
            logger.debug("Failed querying PyTorch CUDA info: %s", e)

        return GPUInfo(available=False)

    def list_models(self) -> List[Dict[str, Any]]:
        """List recommended models with compatibility status."""
        gpu = self.get_gpu_info()
        items = []
        for model in RECOMMENDED_MODELS.values():
            fits = (model.required_vram_mb <= gpu.total_vram_mb) if gpu.available else False
            target_path = self.models_dir / model.filename
            is_downloaded = target_path.exists()
            items.append({
                **model.model_dump(),
                "fits_your_gpu": fits,
                "is_downloaded": is_downloaded,
                "local_path": str(target_path) if is_downloaded else None,
            })
        return items

    def download_model(
        self,
        model_key: str,
        dest_dir: Optional[Path] = None,
    ) -> Path:
        """
        Download a specific model's GGUF file from Hugging Face Hub on demand.
        Does NOT download automatically; only executed upon explicit invocation.
        """
        if model_key not in RECOMMENDED_MODELS:
            raise ValueError(f"Unknown model key '{model_key}'. Available: {list(RECOMMENDED_MODELS.keys())}")

        from huggingface_hub import hf_hub_download

        model_spec = RECOMMENDED_MODELS[model_key]
        target_dir = dest_dir or self.models_dir
        target_dir.mkdir(parents=True, exist_ok=True)

        logger.info(
            "Downloading Hugging Face model checkpoint",
            repo=model_spec.repo_id,
            file=model_spec.filename,
            size_gb=model_spec.file_size_gb,
        )

        downloaded_path = hf_hub_download(
            repo_id=model_spec.repo_id,
            filename=model_spec.filename,
            local_dir=str(target_dir),
            local_dir_use_symlinks=False,
        )
        return Path(downloaded_path)

    def create_ollama_modelfile(
        self,
        model_name: str,
        gguf_path: Path,
        context_length: int = 4096,
        system_prompt: Optional[str] = None,
    ) -> Path:
        """
        Generate an Ollama Modelfile configured for 100% GPU layer offload.
        """
        abs_gguf = gguf_path.resolve()
        lines = [
            f"FROM {abs_gguf}",
            "PARAMETER num_gpu 99",  # Offload all layers to GPU VRAM
            f"PARAMETER num_ctx {context_length}",
        ]
        if system_prompt:
            lines.append(f'SYSTEM """{system_prompt}"""')

        modelfile_path = self.models_dir / f"Modelfile.{model_name}"
        modelfile_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return modelfile_path

    def import_to_ollama(
        self,
        model_name: str,
        gguf_path: Path,
        context_length: int = 4096,
    ) -> bool:
        """
        Register a downloaded Hugging Face GGUF model into Ollama so it runs
        with full GPU acceleration without needing a separate inference daemon.
        """
        ollama_bin = shutil.which("ollama")
        if not ollama_bin:
            logger.warning("Ollama binary not found in PATH")
            return False

        modelfile = self.create_ollama_modelfile(
            model_name=model_name,
            gguf_path=gguf_path,
            context_length=context_length,
        )

        try:
            logger.info("Importing model into Ollama", model=model_name, gguf=str(gguf_path))
            res = subprocess.run(
                [ollama_bin, "create", model_name, "-f", str(modelfile)],
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            if res.returncode == 0:
                logger.info("Successfully imported model into Ollama", model=model_name)
                return True
            else:
                logger.error("Failed to import model into Ollama", error=res.stderr)
                return False
        except Exception as exc:
            logger.error("Error running ollama create", error=str(exc))
            return False
