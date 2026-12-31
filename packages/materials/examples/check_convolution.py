"""Deterministic role workflow for one declared 2-D convolution exercise."""

import argparse
import json
from pathlib import Path
import re

from pydantic import TypeAdapter

from multimodal_plugin import CourseSource, prepare_course_evidence

SOURCE = TypeAdapter(CourseSource)
DIGITS = "零一二三四五六七八九"
NUMBER = r"(?:[0-9]{1,4}|[零一二三四五六七八九十两]{1,4})"
DIMENSIONS = re.compile(
    rf"输出(?:尺寸|大小|维度)?(?:仍然|还是|是|为|等于)?\s*[：:]?\s*({NUMBER})\s*[×xX乘*]\s*({NUMBER})"
)


def number(text):
    if text.isascii():
        return int(text)
    text = text.replace("两", "二")
    if "十" in text:
        tens, ones = text.split("十", 1)
        return (DIGITS.index(tens) if tens else 1) * 10 + (
            DIGITS.index(ones) if ones else 0
        )
    return int("".join(str(DIGITS.index(c)) for c in text))


def locate_claims(records):
    claims = []
    for segment in records:
        text = segment.get("reviewed_text", segment["text"])
        for match in DIMENSIONS.finditer(text):
            try:
                size = [number(match[1]), number(match[2])]
            except ValueError:
                continue
            location = {
                key: segment[key]
                for key in ("start_s", "end_s", "page", "image_path")
                if key in segment
            }
            claims.append(
                {
                    "source_id": segment["source_id"],
                    "segment_id": segment["segment_id"],
                    "method": segment["method"],
                    "review_status": segment["review_status"],
                    "quote": match[0],
                    "size": size,
                    **location,
                }
            )
    return claims


def calculate(input_size, kernel, stride, padding):
    if (
        min(input_size, kernel, stride) < 1
        or padding < 0
        or input_size + 2 * padding < kernel
    ):
        raise ValueError("Invalid square convolution parameters.")
    side = (input_size + 2 * padding - kernel) // stride + 1
    return {
        "inputs": dict(
            input_size=input_size,
            kernel=kernel,
            stride=stride,
            padding=padding,
            dilation=1,
        ),
        "calculation": f"floor(({input_size} + 2 × {padding} − {kernel}) / {stride}) + 1 = {side}",
        "size": [side, side],
    }


def audit(video, slides, *, input_size, kernel, stride, padding, reviews=()):
    if (
        video.kind != "video"
        or slides.kind not in {"ppt", "pptx"}
        or video.course_id != slides.course_id
    ):
        raise ValueError(
            "Supply one MP4 result and one PPTX result from the same course."
        )
    if video.source_id == slides.source_id:
        raise ValueError("The inputs need distinct source IDs.")

    payloads = [
        source.model_dump(mode="json") for source in (video, slides) if source.segments
    ]
    handoff = prepare_course_evidence(payloads, reviews=reviews)
    claims = locate_claims(handoff["usable_evidence"] + handoff["pending_review"])
    calculator = calculate(input_size, kernel, stride, padding)
    speech = {
        tuple(c["size"])
        for c in claims
        if c["method"] == "asr" and c["review_status"] == "reviewed"
    }
    deck = {tuple(c["size"]) for c in claims if c["method"] == "slide_text"}
    if len(speech) != 1 or len(deck) != 1:
        status = "needs_review"
    elif speech != deck:
        status = "conflict_checked"
    elif speech == {tuple(calculator["size"])}:
        status = "consistent"
    else:
        status = "both_disagree_with_calculation"

    for claim in claims:
        claim["matches_calculation"] = claim["size"] == calculator["size"]
    return {
        "course_id": video.course_id,
        "status": status,
        "roles": [
            {"role": "材料解析", "claims": claims},
            {
                "role": "事实审核",
                **calculator,
                "scope": "仅核查调用方指定的一道二维等边卷积练习，参数需由调用方确认。",
            },
            {
                "role": "教学资源",
                "output_size": calculator["size"] if status != "needs_review" else None,
                "supported_by": [
                    {key: claim[key] for key in ("source_id", "segment_id")}
                    for claim in claims
                    if status != "needs_review"
                    and claim["matches_calculation"]
                    and claim["review_status"] != "needs_review"
                ],
            },
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("slides", type=Path)
    for key in ("input-size", "kernel", "stride", "padding"):
        parser.add_argument("--" + key, type=int, required=True)
    parser.add_argument(
        "--reviews", type=Path, help="JSON list of manual evidence reviews"
    )
    args = parser.parse_args()
    try:
        report = audit(
            SOURCE.validate_json(args.video.read_bytes()),
            SOURCE.validate_json(args.slides.read_bytes()),
            input_size=args.input_size,
            kernel=args.kernel,
            stride=args.stride,
            padding=args.padding,
            reviews=json.loads(args.reviews.read_bytes()) if args.reviews else (),
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
