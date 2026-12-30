from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import TypeAdapter, ValidationError

from examples.check_convolution import audit
from multimodal_plugin import CourseSource, MultimodalParser
from multimodal_plugin.schema import SpeechSegment
from multimodal_plugin.video import speech_chunks

ADAPTER = TypeAdapter(CourseSource)
IDS = dict(course_id="cnn-01", source_id="lecture-v1")


@pytest.fixture
def deck_file(tmp_path):
    pptx = pytest.importorskip("pptx")
    from pptx.util import Inches

    deck = pptx.Presentation()
    title = deck.slides.add_slide(deck.slide_layouts[5])
    title.shapes.title.text = "演示课件"
    deck.slides.add_slide(deck.slide_layouts[6])
    table_slide = deck.slides.add_slide(deck.slide_layouts[6])
    table = table_slide.shapes.add_table(1, 2, *(Inches(1),) * 4).table
    table.cell(0, 0).text = "计算结果"
    table.cell(0, 1).text = "输出尺寸为30×30。"
    table_slide.notes_slide.notes_text_frame.text = "这一页讨论卷积输出"
    path = tmp_path / "合成课件.pptx"
    deck.save(path)
    return path


def test_slide_pages_tables_notes(deck_file):
    parsed = MultimodalParser().parse(path=deck_file, **IDS)
    assert parsed["schema_version"] == "1.1"
    assert parsed["total_pages"] == 3
    assert parsed["content_sha256"] == sha256(deck_file.read_bytes()).hexdigest()
    assert [(r["page"], r["section"], r["text"]) for r in parsed["segments"]] == [
        (1, "title", "演示课件"),
        (3, "table", "计算结果 | 输出尺寸为30×30。"),
        (3, "notes", "这一页讨论卷积输出"),
    ]
    assert json.loads(json.dumps(parsed)) == parsed


def test_video_mapping_and_conflict(monkeypatch, tmp_path, deck_file):
    video = tmp_path / "合成视频.mp4"
    video.write_bytes(b"only a fake ASR input for this unit test")
    segment = SpeechSegment(
        segment_id="s00001", start_s=11.5, end_s=13, text="输出尺寸为三十二乘三十二。"
    )
    monkeypatch.setattr(
        "multimodal_plugin.parser.transcribe", lambda path, model: (20, (segment,))
    )
    parser = MultimodalParser()
    speech = ADAPTER.validate_python(parser.parse(path=video, **IDS))
    slides = ADAPTER.validate_python(
        parser.parse(path=deck_file, course_id="cnn-01", source_id="slides-v1")
    )
    params = dict(input_size=32, kernel=3, stride=1, padding=0)
    assert audit(speech, slides, **params)["status"] == "needs_review"
    review = dict(
        review_id="r1",
        source_id=speech.source_id,
        content_sha256=speech.content_sha256,
        segment_id=segment.segment_id,
        reviewer="验收",
        reviewed_at="2026-12-30T12:00:00Z",
        reason="确认示例的语音片段",
    )
    report = audit(speech, slides, reviews=[review], **params)
    assert report["status"] == "conflict_checked"
    claims = report["roles"][0]["claims"]
    assert claims[0]["start_s"] == 11.5
    assert claims[0]["matches_calculation"] is False
    assert claims[1]["page"] == 3
    assert report["roles"][2]["output_size"] == [30, 30]
    assert report["roles"][2]["supported_by"] == [
        {"source_id": "slides-v1", "segment_id": "p0003-b001"}
    ]
    empty = slides.model_copy(update={"segments": ()})
    assert audit(speech, empty, **params)["status"] == "needs_review"
    with pytest.raises(ValueError, match="same course"):
        audit(speech, slides.model_copy(update={"course_id": "other"}), **params)


def test_identifiers_and_format(tmp_path):
    with pytest.raises(ValidationError):
        MultimodalParser().parse(
            path=tmp_path / "any.mp4", course_id="demo", source_id="../bad"
        )
    with pytest.raises(ValueError, match="Supported formats"):
        MultimodalParser().parse(path=Path("bad.docx"), **IDS)


def test_contract_rejects_invalid_evidence():
    source = dict(
        schema_version="1.0",
        course_id="demo",
        source_id="v",
        filename="v.mp4",
        kind="video",
        content_sha256="0" * 64,
        duration_s=10,
        model="base",
    )
    segment = dict(segment_id="s", text="例", method="asr", start_s=2, end_s=3)
    for items in (
        [dict(segment, end_s=11)],
        [dict(segment, start_s=4)],
        [segment, segment],
    ):
        with pytest.raises(ValidationError):
            ADAPTER.validate_python(dict(source, segments=items))


def test_split_preserves_recognition_times():
    words = [
        SimpleNamespace(word="这是卷积计算。", start=2, end=3.1),
        SimpleNamespace(word="继续。", start=4.2, end=5),
    ]
    assert list(speech_chunks([SimpleNamespace(words=words)])) == [
        (2, 3.1, "这是卷积计算。"),
        (4.2, 5, "继续。"),
    ]
