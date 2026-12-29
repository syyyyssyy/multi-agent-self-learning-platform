"""Command-line interface for the local parser."""

import argparse
import json
from pathlib import Path
import sys

from .parser import MultimodalParser


def main():
    parser = argparse.ArgumentParser(
        description="Parse a local teaching MP4 or PPTX into evidence JSON."
    )
    parser.add_argument("path", type=Path)
    parser.add_argument("--course-id", required=True)
    parser.add_argument("--source-id", required=True)
    parser.add_argument(
        "--model", default="base", help="Faster-Whisper model name or local directory"
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if (
            args.path.resolve() == args.out.resolve()
            or args.out.suffix.lower() != ".json"
        ):
            raise ValueError("Choose a separate .json output file.")
        result = MultimodalParser(args.model).parse(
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
