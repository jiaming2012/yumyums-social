"""Step 2: Transcribe clips or parse a user-provided script into SRT subtitles."""

from pathlib import Path

from faster_whisper import WhisperModel

import config

_model = None


def _get_model():
    global _model
    if _model is None:
        print(f"  Loading Whisper '{config.WHISPER_MODEL}' model...")
        _model = WhisperModel(config.WHISPER_MODEL, compute_type="int8")
    return _model


def _format_timestamp(seconds: float) -> str:
    """Format seconds as SRT timestamp: HH:MM:SS,mmm"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _parse_time(t: str) -> float:
    """Parse a time string like '0:05', '1:23', or '0:00:05' into seconds."""
    parts = t.strip().split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    elif len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    return float(t)


def script_to_srt(script_path: str | Path, output_srt: str | Path) -> Path:
    """Convert a script file to SRT format.

    Script format (one line per subtitle):
        0:00 - 0:05 | What's the rating?
        0:05 - 0:07 | Want me to give it a 10?
    """
    script_path = Path(script_path)
    output_srt = Path(output_srt)

    lines = []
    i = 0
    for raw_line in script_path.read_text(encoding="utf-8").strip().splitlines():
        raw_line = raw_line.strip()
        if not raw_line or raw_line.startswith("#"):
            continue

        if "|" not in raw_line:
            print(f"  Skipping malformed line: {raw_line}")
            continue

        time_part, text = raw_line.split("|", 1)
        text = text.strip()

        # Parse "0:00 - 0:05"
        time_parts = time_part.split("-")
        if len(time_parts) != 2:
            print(f"  Skipping malformed line: {raw_line}")
            continue

        start = _parse_time(time_parts[0])
        end = _parse_time(time_parts[1])

        i += 1
        lines.append(f"{i}")
        lines.append(f"{_format_timestamp(start)} --> {_format_timestamp(end)}")
        lines.append(text)
        lines.append("")

    srt_content = "\n".join(lines)
    output_srt.write_text(srt_content, encoding="utf-8")
    print(f"  Wrote {output_srt.name} from script ({i} segments)")

    return output_srt


def transcribe(clip_path: str | Path) -> Path:
    """Transcribe a video clip and write an SRT file. Returns the SRT path."""
    clip_path = Path(clip_path)
    srt_path = clip_path.with_suffix(".srt")

    model = _get_model()
    print(f"  Transcribing {clip_path.name}...")
    segments, info = model.transcribe(str(clip_path), language="en")

    lines = []
    for i, seg in enumerate(segments, 1):
        start = _format_timestamp(seg.start)
        end = _format_timestamp(seg.end)
        text = seg.text.strip()
        lines.append(f"{i}")
        lines.append(f"{start} --> {end}")
        lines.append(text)
        lines.append("")

    srt_content = "\n".join(lines)
    srt_path.write_text(srt_content, encoding="utf-8")
    segment_count = i if lines else 0
    print(f"  Wrote {srt_path.name} ({segment_count} segments)")

    return srt_path
