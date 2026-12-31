"""Local single-job adapter. The API owns authentication and storage paths."""
import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

from . import MultimodalParser, SmolVLMAnalyzer, prepare_course_evidence


def parse_upload(path: Path, assets: Path) -> dict:
    checkpoint = os.getenv("MATERIAL_VISION_MODEL")
    parser = MultimodalParser(
        os.getenv("WHISPER_MODEL", "base"),
        asset_dir=assets,
        visual_analyzer=SmolVLMAnalyzer(Path(checkpoint)) if checkpoint else None,
        soffice=Path(os.environ["SOFFICE"]) if os.getenv("SOFFICE") else None,
    )
    source = parser.parse(course_id="workspace", source_id="file-" + uuid4().hex, path=path)
    handoff = prepare_course_evidence([source])
    # Preserve the native schema for the CLI. This adapter adds an explicit
    # review marker even for transcribers with no word probabilities.
    pending = {r["segment_id"] for r in handoff["pending_review"]}
    for segment in source["segments"]:
        if segment["segment_id"] in pending:
            segment["review_status"] = "needs_review"
    return source


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("path", type=Path)
    cli.add_argument("assets", type=Path)
    cli.add_argument("result", type=Path)
    args = cli.parse_args()
    source = parse_upload(args.path, args.assets)
    args.result.write_text(json.dumps(source, ensure_ascii=False, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
