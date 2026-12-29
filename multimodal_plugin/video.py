"""Decode a local MP4 in process and run timed Chinese ASR."""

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


def extract_audio(path: Path, wav_path: Path) -> float:
    try:
        import av
    except ImportError as exc:
        raise RuntimeError("Install the [video] extra to read MP4 files.") from exc

    options = {"enable_drefs": "0", "protocol_whitelist": "file"}
    with (
        path.open("rb") as source,
        av.open(source, format="mov", options=options) as media,
    ):
        if not media.streams.video or not media.streams.audio:
            raise ValueError("The MP4 needs both a video stream and an audio stream.")
        if not media.duration or not 0 < media.duration <= 3 * 3600 * av.time_base:
            raise ValueError("The MP4 must have a known duration of at most 3 hours.")
        duration = media.duration / av.time_base
        origin = (media.start_time or 0) / av.time_base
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
    return WhisperModel(model, device="cpu", compute_type="int8")


def speech_chunks(segments):
    for segment in segments:
        if not segment.words:
            yield segment.start, segment.end, segment.text
            continue
        start = segment.words[0].start
        text = ""
        for index, word in enumerate(segment.words):
            if not text:
                start = word.start
            text += word.word
            sentence_end = text.endswith(("。", "！", "？", "，", ",", "?", "!"))
            if (
                index == len(segment.words) - 1
                or len(text) >= 32
                or word.end - start >= 7
                or sentence_end
                and len(text) >= 7
            ):
                yield start, word.end, text
                text = ""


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
        for start, end, text in speech_chunks(segments):
            if math.isfinite(start) and math.isfinite(end):
                start = max(0.0, round(float(start), 3))
                end = min(duration, round(float(end), 3))
                if start < end and text.strip():
                    rows.append((start, end, text))
        if not rows:
            raise ValueError("No speech was recognized from the audio.")
        rows.sort(key=lambda row: row[0])
        return duration, tuple(
            SpeechSegment(
                segment_id=f"s{index:05d}", start_s=start, end_s=end, text=text
            )
            for index, (start, end, text) in enumerate(rows, 1)
        )
