"""Local single-job adapter. The API owns authentication and storage paths."""
import argparse
import json
import os
import sys
import logging
from pathlib import Path
from uuid import uuid4

from . import GLMFlashAnalyzer, MultimodalParser, SmolVLMAnalyzer


def parse_upload(path: Path, assets: Path, config=None) -> dict:
    config = config or {}
    provider = config.get("provider", "local")
    checkpoint = os.getenv("MATERIAL_VISION_MODEL")
    analyzer = None
    if provider != "local":
        analyzer = GLMFlashAnalyzer(config.get("key", ""), provider=provider)
    elif checkpoint:
        analyzer = SmolVLMAnalyzer(Path(checkpoint))
    parser = MultimodalParser(
        os.getenv("WHISPER_MODEL", "base"),
        asset_dir=assets,
        visual_analyzer=analyzer,
        pdf_fast=not config.get("fullPdf", False),
        fast_video=True,
        render_slides=path.suffix.lower() in {'.ppt', '.pptx'},
        soffice=Path(os.environ["SOFFICE"]) if os.getenv("SOFFICE") else None,
    )
    source = parser.parse(course_id="workspace", source_id="file-" + uuid4().hex, path=path)
    for segment in source["segments"]:
        segment.pop("review_status", None)
    return source


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("path", type=Path)
    cli.add_argument("assets", type=Path)
    cli.add_argument("result", type=Path)
    cli.add_argument("--config-stdin", action="store_true")
    args = cli.parse_args()
    logging.basicConfig(format="%(asctime)s %(message)s")
    logging.getLogger("materials").setLevel(logging.INFO)
    config = json.loads(sys.stdin.buffer.read() or b"{}") if args.config_stdin else {}
    source = parse_upload(args.path, args.assets, config)
    args.result.write_text(json.dumps(source, ensure_ascii=False, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
