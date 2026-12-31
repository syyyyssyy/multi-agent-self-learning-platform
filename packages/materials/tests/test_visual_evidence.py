from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from multimodal_plugin import (
    CourseSource,
    MultimodalParser,
    NoEvidenceError,
    Recognition,
    prepare_course_evidence,
)

IDS = dict(course_id="demo", source_id="revision-1")
SOURCE = TypeAdapter(CourseSource)


@pytest.fixture
def image_file(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    path = tmp_path / "screenshot.PNG"
    Image.new("RGB", (96, 64), "white").save(path)
    return path


@pytest.fixture
def raster_deck(tmp_path, image_file):
    pptx = pytest.importorskip("pptx")
    from pptx.util import Inches

    deck = pptx.Presentation()
    for page in range(3):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        if page < 2:
            group = slide.shapes.add_group_shape()
            group.shapes.add_picture(str(image_file), Inches(1), Inches(1))
        if page == 0:
            slide.shapes.add_textbox(*(Inches(1),) * 4).text = "Native title"
    path = tmp_path / "课件.pptx"
    deck.save(path)
    return path


def test_mixed_and_image_only_pages(raster_deck, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "multimodal_plugin.vision.recognize_text",
        lambda _: (Recognition(text="SCREEN LABEL", confidence=0.87),),
    )
    calls = []

    def describe(png, context):
        calls.append(context)
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        return Recognition(text="Two blocks are connected by an arrow.", model="test-model")

    assets = tmp_path / "assets"
    result = MultimodalParser(asset_dir=assets, visual_analyzer=describe).parse(
        path=raster_deck,
        **IDS,
    )
    assert [(s["page"], s["method"]) for s in result["segments"]] == [
        (1, "slide_text"),
        (1, "ocr"),
        (1, "visual"),
        (2, "ocr"),
        (2, "visual"),
    ]
    assert [item.page for item in calls] == [1, 2]
    assert all(
        item.scope == "embedded" and item.source_id == IDS["source_id"]
        for item in calls
    )
    assert result["issues"] == [{"code": "slide_no_text", "page": 3}]
    assert result["segments"][1]["confidence"] == 0.87
    assert "confidence" not in result["segments"][2]
    assert result["segments"][2]["model"] == "test-model"
    for image in result["images"]:
        data = (assets / image["image_path"]).read_bytes()
        assert image["image_path"] == f"images/{sha256(data).hexdigest()}.png"
    SOURCE.validate_python(result)
    result["segments"][3]["page"] = 3
    with pytest.raises(ValidationError, match="missing image"):
        SOURCE.validate_python(result)


def test_native_fallback_reports_skipped_images(raster_deck):
    result = MultimodalParser().parse(path=raster_deck, **IDS)
    assert [s["method"] for s in result["segments"]] == ["slide_text"]
    assert result["issues"] == [
        {"code": "slide_images_skipped", "page": 1},
        {"code": "slide_images_skipped", "page": 2},
        {"code": "slide_no_text", "page": 2},
        {"code": "slide_no_text", "page": 3},
    ]


def test_empty_image_reports_model_failures(image_file, tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError("backend error")

    monkeypatch.setattr("multimodal_plugin.vision.recognize_text", lambda _: ())
    parser = MultimodalParser(asset_dir=tmp_path, visual_analyzer=fail)
    with pytest.raises(NoEvidenceError) as error:
        parser.parse(path=image_file, **IDS)
    assert [issue.code for issue in error.value.issues] == [
        "ocr_no_text",
        "visual_failed",
    ]
    assert "backend error" not in str(error.value)


def test_legacy_import_keeps_original_identity(raster_deck, tmp_path, monkeypatch):
    source = tmp_path / "legacy.PPT"
    source.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + b"test")
    calls = []

    def convert(path, target_dir, filter_name, soffice):
        calls.append((path, filter_name))
        return raster_deck

    monkeypatch.setattr("multimodal_plugin.slides.convert_file", convert)
    result = MultimodalParser().parse(path=source, **IDS)
    assert calls == [(source, "pptx:Impress Office Open XML")]
    assert result["kind"] == "ppt"
    assert result["filename"] == "legacy.PPT"
    assert result["content_sha256"] == sha256(source.read_bytes()).hexdigest()
    assert result["total_pages"] == 3


def test_unreviewed_legacy_asr_and_revision_history(raster_deck):
    slides = MultimodalParser().parse(path=raster_deck, **IDS)
    speech = dict(
        schema_version="1.0",
        kind="video",
        course_id=IDS["course_id"],
        source_id="video-v1",
        filename="lesson.mp4",
        content_sha256="a" * 64,
        duration_s=4,
        model="base",
        segments=[dict(method="asr", segment_id="s1", start_s=1, end_s=2, text="Raw.")],
    )
    result = prepare_course_evidence([speech, slides])
    assert result["sources"][1]["content_sha256"] == slides["content_sha256"]
    assert result["usable_evidence"][0]["section"] == "body"
    assert result["pending_review"][0]["start_s"] == 1
    correction = dict(
        review_id="r1",
        source_id="video-v1",
        segment_id="s1",
        content_sha256="a" * 64,
        reviewer="reviewer",
        reviewed_at="2026-12-30T10:00:00+08:00",
        reason="Replay",
        corrected_text="Reviewed.",
    )
    confirmation = dict(
        correction, review_id="r2", reviewed_at="2026-12-30T10:01:00+08:00"
    )
    confirmation.pop("corrected_text")
    result = prepare_course_evidence(
        [speech, slides], reviews=[correction, confirmation]
    )
    assert result["pending_review"] == []
    row = result["usable_evidence"][0]
    assert (row["text"], row["reviewed_text"], row["review_status"]) == (
        "Raw.",
        "Reviewed.",
        "reviewed",
    )
    assert [item["review_id"] for item in row["reviews"]] == ["r1", "r2"]
    with pytest.raises(ValueError, match="missing or changed"):
        prepare_course_evidence(
            [speech, slides], reviews=[dict(correction, content_sha256="b" * 64)]
        )


def test_silent_mp4_keeps_actual_frame_time(tmp_path, monkeypatch):
    av = pytest.importorskip("av")
    Image = pytest.importorskip("PIL.Image")
    path = tmp_path / "silent.mp4"
    with av.open(str(path), "w") as video:
        stream = video.add_stream("mpeg4", rate=4)
        stream.width, stream.height = 96, 64
        stream.pix_fmt = "yuv420p"
        for _ in range(8):
            frame = av.VideoFrame.from_image(Image.new("RGB", (96, 64), "white"))
            for packet in stream.encode(frame):
                video.mux(packet)
        for packet in stream.encode():
            video.mux(packet)

    monkeypatch.setattr(
        "multimodal_plugin.vision.recognize_text",
        lambda _: (Recognition(text="Board text"),),
    )
    result = MultimodalParser(asset_dir=tmp_path / "assets", frame_count=2).parse(
        path=path, **IDS
    )
    assert result["issues"] == [{"code": "asr_unavailable"}]
    assert result["duration_s"] == 2
    assert [(row["start_s"], row["end_s"]) for row in result["segments"]] == [
        (0.5, 0.5),
        (1.5, 1.5),
    ]
    assert len(result["images"]) == 2
    SOURCE.validate_python(result)
    assert prepare_course_evidence([result])["usable_evidence"] == []


def test_unsupported_files_show_actionable_error(tmp_path):
    source = Path(tmp_path) / "legacy.ppt"
    source.write_bytes(b"not a PowerPoint")
    with pytest.raises(ValueError, match="not a supported PowerPoint"):
        MultimodalParser().parse(path=source, **IDS)


def test_rendered_page_assets_use_pdf_page_order(raster_deck, tmp_path, monkeypatch):
    pytest.importorskip("pypdfium2")
    from PIL import Image

    pdf_path = tmp_path / "pages.pdf"
    pages = [Image.new("RGB", (96, 64), color) for color in ("white", "gray", "black")]
    pages[0].save(pdf_path, save_all=True, append_images=pages[1:])
    monkeypatch.setattr("multimodal_plugin.slides.convert_file", lambda *args: pdf_path)
    monkeypatch.setattr("multimodal_plugin.vision.recognize_text", lambda _: ())
    contexts = []

    def describe(png, context):
        contexts.append(context)
        return Recognition(text=f"Preview of sheet {context.page}")

    result = MultimodalParser(
        asset_dir=tmp_path,
        visual_analyzer=describe,
        render_slides=True,
    ).parse(path=raster_deck, **IDS)
    assert [(item.scope, item.page) for item in contexts] == [
        ("page", 1),
        ("page", 2),
        ("page", 3),
    ]
    assert [(item["scope"], item["page"]) for item in result["images"]] == [
        ("page", 1),
        ("page", 2),
        ("page", 3),
    ]
    assert len({item["image_path"] for item in result["images"]}) == 3

    # A mismatched PDF page count must not produce references to wrong pages.
    short_pdf = tmp_path / "short.pdf"
    pages[0].save(short_pdf)
    monkeypatch.setattr(
        "multimodal_plugin.slides.convert_file", lambda *args: short_pdf
    )
    fallback = MultimodalParser(
        asset_dir=tmp_path,
        visual_analyzer=describe,
        render_slides=True,
    ).parse(path=raster_deck, **IDS)
    assert fallback["issues"][0] == {"code": "slide_render_failed"}
    assert [item["scope"] for item in fallback["images"]] == ["embedded", "embedded"]


def test_video_prioritizes_visible_scene_change(tmp_path):
    av = pytest.importorskip("av")
    Image = pytest.importorskip("PIL.Image")
    from io import BytesIO
    from multimodal_plugin.video import sample_frames

    path = tmp_path / "change.mp4"
    with av.open(str(path), "w") as video:
        stream = video.add_stream("mpeg4", rate=12)
        stream.width, stream.height = 128, 72
        stream.pix_fmt = "yuv420p"
        for index in range(24):
            color = "navy" if index < 15 else "orange"
            frame = av.VideoFrame.from_image(Image.new("RGB", (128, 72), color))
            for packet in stream.encode(frame):
                video.mux(packet)
        for packet in stream.encode():
            video.mux(packet)

    [(duration, at_s, png)] = list(sample_frames(path, 1))
    assert 1.25 <= at_s < duration == 2
    with Image.open(BytesIO(png)) as frame:
        red, green, blue = frame.getpixel((64, 36))
    assert red > green > blue
