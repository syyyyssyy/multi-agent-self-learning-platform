"""Decode a local MP4 in process and run timed Chinese ASR."""

from contextlib import contextmanager
from functools import lru_cache
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
import wave

from .schema import SpeechSegment

SAMPLE_RATE = 16000
ASR_LOCK = Lock()


def write_pcm(audio, frame, origin, limit):
    cursor = audio.getnframes()
    start = (
        round((frame.time - origin) * SAMPLE_RATE) if frame.time is not None else cursor
    )
    end = min(limit, start + frame.samples)
    if end <= max(cursor, start):
        return
    silence = bytes(SAMPLE_RATE * 2)
    while cursor < start:
        samples = min(start - cursor, SAMPLE_RATE)
        audio.writeframesraw(silence[: samples * 2])
        cursor += samples
    audio.writeframesraw(
        bytes(frame.planes[0])[(cursor - start) * 2 : (end - start) * 2]
    )


@contextmanager
def open_video(path: Path):
    try:
        import av
    except ImportError as exc:
        raise RuntimeError("Install the [video] extra to read MP4 files.") from exc

    options = {"enable_drefs": "0", "protocol_whitelist": "file"}
    with (
        path.open("rb") as source,
        av.open(source, format="mov", options=options) as media,
    ):
        if not media.streams.video:
            raise ValueError("The MP4 needs a video stream.")
        if not media.duration or not 0 < media.duration <= 3 * 3600 * av.time_base:
            raise ValueError("The MP4 must have a known duration of at most 3 hours.")
        duration = media.duration / av.time_base
        origin = (media.start_time or 0) / av.time_base
        yield media, duration, origin


def extract_audio(path: Path, wav_path: Path) -> float:
    with open_video(path) as (media, duration, origin):
        import av

        if not media.streams.audio:
            raise ValueError("The MP4 has no audio stream.")
        limit = round(duration * SAMPLE_RATE)
        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        deadline = monotonic() + 600
        with wave.open(str(wav_path), "wb") as audio:
            audio.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            for frame in media.decode(audio=0):
                if monotonic() >= deadline:
                    raise RuntimeError("Audio extraction timed out.")
                for pcm in resampler.resample(frame):
                    write_pcm(audio, pcm, origin, limit)
            for pcm in resampler.resample(None):
                write_pcm(audio, pcm, origin, limit)
            if not audio.getnframes():
                raise ValueError("The MP4 has no decodable audio.")
    return duration


@lru_cache(maxsize=1)
def load_model(model: str):
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Install the [video] extra to transcribe audio.") from exc
    # A named model that is already in the Hugging Face cache can be opened
    # without a network metadata lookup.  The lookup was taking ~20s per
    # subprocess; local-first keeps the first parse fast while still allowing
    # a fresh machine to download the model.
    try:
        return WhisperModel(model, device="cpu", compute_type="int8", local_files_only=True)
    except Exception:
        return WhisperModel(model, device="cpu", compute_type="int8")


def speech_chunks(segments, *, with_confidence=False):
    for segment in segments:
        if not segment.words:
            row = (segment.start, segment.end, segment.text)
            yield (*row, None) if with_confidence else row
            continue
        start = segment.words[0].start
        text = ""
        probabilities = []
        for index, word in enumerate(segment.words):
            if not text:
                start = word.start
            text += word.word
            probabilities.append(getattr(word, "probability", None))
            sentence_end = text.endswith(("。", "！", "？", "，", ",", "?", "!"))
            if (
                index == len(segment.words) - 1
                or len(text) >= 32
                or word.end - start >= 7
                or sentence_end
                and len(text) >= 7
            ):
                row = (start, word.end, text)
                confidence = (
                    min(probabilities)
                    if all(
                        value is not None and 0 <= value <= 1 for value in probabilities
                    )
                    else None
                )
                yield (*row, confidence) if with_confidence else row
                text = ""
                probabilities.clear()


def transcribe(path: Path, model: str) -> tuple[float, tuple[SpeechSegment, ...]]:
    with ASR_LOCK, TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "speech.wav"
        duration = extract_audio(path, wav_path)
        segments, _ = load_model(model).transcribe(
            str(wav_path),
            language="zh",
            vad_filter=True,
            beam_size=3,
            word_timestamps=True,
            condition_on_previous_text=False,
        )
        rows = []
        for start, end, text, confidence in speech_chunks(
            segments, with_confidence=True
        ):
            if math.isfinite(start) and math.isfinite(end):
                start = max(0.0, round(float(start), 3))
                end = min(duration, round(float(end), 3))
                if start < end and text.strip():
                    rows.append((start, end, text, confidence))
        if not rows:
            raise ValueError("No speech was recognized from the audio.")
        rows.sort(key=lambda row: row[0])
        return duration, tuple(
            SpeechSegment(
                segment_id=f"s{index:05d}",
                start_s=start,
                end_s=end,
                text=text,
                confidence=confidence,
                review_status="needs_review",
            )
            for index, (start, end, text, confidence) in enumerate(rows, 1)
        )


def nearest_frame(media, stream, target, origin, duration, deadline):
    media.seek(math.floor(target * 1_000_000), backward=True)
    nearest = None
    for frame in media.decode(stream):
        if monotonic() >= deadline:
            raise RuntimeError("Video frame extraction timed out.")
        if frame.time is None or not 0 <= frame.time - origin <= duration:
            continue
        if nearest is None or abs(frame.time - target) < abs(nearest.time - target):
            nearest = frame
        if frame.time >= target:
            break
    return nearest


def sample_frames(path: Path, count: int):
    """Select one frame per time window, preferring a visible scene change."""
    from .vision import png_bytes

    with open_video(path) as (media, duration, origin):
        stream = media.streams.video[0]
        width_s = duration / count
        seen = set()
        previous_signature = None
        for index in range(count):
            deadline = monotonic() + 10
            candidates = []
            best_change = 0.04
            changed_frame = None
            for fraction in (0.17, 0.5, 0.83):
                target = origin + width_s * (index + fraction)
                frame = nearest_frame(media, stream, target, origin, duration, deadline)
                if frame is None:
                    continue
                candidates.append((abs(fraction - 0.5), frame))
                signature = (
                    frame.reformat(width=48, height=27, format="rgb24")
                    .to_image()
                    .tobytes()
                )
                if previous_signature is not None:
                    change = sum(
                        abs(current - previous) >= 30
                        for current, previous in zip(
                            signature, previous_signature, strict=True
                        )
                    ) / len(signature)
                    if change > best_change:
                        best_change, changed_frame = change, frame
                previous_signature = signature
            if not candidates:
                continue
            selected = (
                changed_frame
                if changed_frame is not None
                else min(candidates, key=lambda candidate: candidate[0])[1]
            )
            at_s = min(round(selected.time - origin, 3), duration)
            if at_s in seen:
                continue
            seen.add(at_s)
            scale = min(1, 1920 / max(selected.width, selected.height))
            image = selected.reformat(
                width=max(1, round(selected.width * scale)),
                height=max(1, round(selected.height * scale)),
                format="rgb24",
            ).to_image()
            yield duration, at_s, png_bytes(image)
