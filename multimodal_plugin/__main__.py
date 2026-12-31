"""Command-line interface for the local parser."""

import argparse
import json
from pathlib import Path
import sys

from .parser import MultimodalParser
from .semantic import SmolVLMAnalyzer
from .zhipu import GLMFlashAnalyzer


def main():
    parser = argparse.ArgumentParser(
        description="Parse a local teaching video, presentation, PDF or image into evidence JSON."
    )
    parser.add_argument("path", type=Path)
    parser.add_argument("--course-id", required=True)
    parser.add_argument("--source-id", required=True)
    parser.add_argument(
        "--model", default="base", help="Faster-Whisper model name or local directory"
    )
    parser.add_argument(
        "--vision",
        action="store_true",
        help="Run local OCR and save referenced images.",
    )
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument(
        "--glm-flash",
        action="store_true",
        help="Send selected images to Zhipu GLM-4.6V-Flash.",
    )
    backend.add_argument(
        "--vision-model",
        type=Path,
        help="Local SmolVLM checkpoint for visual descriptions.",
    )
    parser.add_argument(
        "--frame-count",
        type=int,
        default=6,
        help="Number of video sample targets (1–24).",
    )
    parser.add_argument(
        "--soffice",
        type=Path,
        help="LibreOffice executable for legacy PPT or page rendering.",
    )
    parser.add_argument(
        "--render-slides",
        action="store_true",
        help="Render whole PowerPoint slides (requires LibreOffice and the [vision] extra).",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if (
            args.path.resolve() == args.out.resolve()
            or args.out.suffix.lower() != ".json"
        ):
            raise ValueError("Choose a separate .json output file.")
        if args.out.exists():
            raise FileExistsError("Choose a new JSON output file.")
        analyzer = SmolVLMAnalyzer(args.vision_model) if args.vision_model else None
        if args.glm_flash:
            analyzer = GLMFlashAnalyzer()
        asset_dir = (
            args.out.with_name(args.out.stem + ".assets")
            if args.vision or args.render_slides or analyzer is not None
            else None
        )
        result = MultimodalParser(
            args.model,
            asset_dir=asset_dir,
            visual_analyzer=analyzer,
            soffice=args.soffice,
            render_slides=args.render_slides,
            frame_count=args.frame_count,
        ).parse(
            course_id=args.course_id,
            source_id=args.source_id,
            path=args.path,
        )
        blob = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as target:
            target.write(blob + "\n")
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
