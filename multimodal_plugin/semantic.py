"""Run a local SmolVLM checkpoint for page, picture and frame descriptions."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock

from .vision import ImageContext, Recognition

PROMPT = (
    "Describe this image in one or two sentences. Focus on visible objects and "
    "their relationships, such as the order of connected boxes or the trend in a "
    "chart. Describe arrows or formulas only when clear. Do not guess unreadable "
    "details or merely transcribe the text."
)
SEMANTIC_LOCK = Lock()


@lru_cache(maxsize=1)
def load_checkpoint(directory: Path):
    try:
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor
    except ImportError as exc:
        raise RuntimeError("Install the [semantic] extra to run SmolVLM.") from exc

    options = dict(local_files_only=True, trust_remote_code=False)
    processor = AutoProcessor.from_pretrained(
        directory, size={"longest_edge": 768}, **options
    )
    model = AutoModelForImageTextToText.from_pretrained(
        directory, torch_dtype=torch.float32, use_safetensors=True, **options
    ).eval()
    return torch, processor, model


class SmolVLMAnalyzer:
    """VisionAnalyzer that accepts a directory of local model files."""

    def __init__(self, model_dir: Path):
        self.directory = Path(model_dir).resolve()
        if not (self.directory / "config.json").is_file() or not any(
            (self.directory / filename).is_file()
            for filename in ("model.safetensors", "model.safetensors.index.json")
        ):
            raise ValueError(
                "Select a local SmolVLM directory with config.json and safetensors weights."
            )

    def __call__(self, png: bytes, context: ImageContext) -> Recognition | None:
        from PIL import Image

        messages = [
            {
                "role": "user",
                "content": [{"type": "image"}, {"type": "text", "text": PROMPT}],
            }
        ]
        with SEMANTIC_LOCK:
            torch, processor, model = load_checkpoint(self.directory)
            prompt = processor.apply_chat_template(messages, add_generation_prompt=True)
            with Image.open(BytesIO(png)) as image:
                inputs = processor(
                    text=prompt, images=[image.convert("RGB")], return_tensors="pt"
                )
            with torch.inference_mode():
                output = model.generate(**inputs, max_new_tokens=96, do_sample=False)
            generated = output[:, inputs["input_ids"].shape[1] :]
            text = processor.batch_decode(generated, skip_special_tokens=True)[
                0
            ].strip()
        return Recognition(text=text, model=self.directory.name) if text else None
