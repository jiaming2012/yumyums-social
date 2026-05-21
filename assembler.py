"""Step 3-5: Burn subtitles, overlay logo, and produce final clips."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import config

FFMPEG = config.FFMPEG
FFPROBE = config.FFPROBE


def _probe(video_path: str) -> dict:
    """Get video stream info via ffprobe."""
    result = subprocess.run(
        [
            FFPROBE, "-v", "quiet",
            "-print_format", "json",
            "-show_streams", "-show_format",
            "-select_streams", "v:0",
            str(video_path),
        ],
        capture_output=True, text=True,
    )
    return json.loads(result.stdout)


def _get_duration(video_path: str) -> float:
    """Get video duration in seconds."""
    info = _probe(video_path)
    return float(info["format"]["duration"])


def _get_resolution(video_path: str) -> tuple[int, int]:
    """Get video width and height."""
    info = _probe(video_path)
    stream = info["streams"][0]
    return int(stream["width"]), int(stream["height"])


def _srt_to_ass(srt_path: Path, ass_path: Path, style: str, play_res_x: int, play_res_y: int):
    """Convert an SRT file to ASS with an embedded style for reliable rendering."""
    srt_text = srt_path.read_text(encoding="utf-8").strip()

    # Parse style fields to calculate line spacing
    style_fields = style.split(",")
    font_size = int(style_fields[2])   # 3rd field is Fontsize
    outline = int(style_fields[16])    # 17th field is Outline
    base_margin = int(style_fields[21])  # 22nd field is MarginV
    line_height = font_size + 2 * outline + 20  # box height + visible gap

    # Parse SRT blocks — split multi-line subtitles into separate events
    # so each line gets its own box with a gap between them
    events = []
    for block in srt_text.split("\n\n"):
        lines = block.strip().splitlines()
        if len(lines) < 3:
            continue
        # lines[0] = index, lines[1] = timestamps, lines[2:] = text
        ts = lines[1].replace(",", ".")
        parts = ts.split(" --> ")
        start = parts[0].strip()
        end = parts[1].strip()
        text_lines = lines[2:]
        # Each line becomes a separate Dialogue with increasing MarginV from bottom
        # MarginV in events overrides (not adds to) the style default, so include base
        for i, text in enumerate(reversed(text_lines)):
            margin_v = base_margin + i * line_height
            events.append(f"Dialogue: 0,{start},{end},Default,,0,0,{margin_v},,{text}")

    ass_content = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_res_x}\n"
        f"PlayResY: {play_res_y}\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: {style}\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "\n".join(events) + "\n"
    )
    ass_path.write_text(ass_content, encoding="utf-8")


def burn_subtitles(clip_path: str, srt_path: str, output_path: str):
    """Burn SRT subtitles into a video clip using an ASS file for reliable styling."""
    width, height = _get_resolution(clip_path)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_ass = Path(tmpdir) / "subs.ass"
        _srt_to_ass(Path(srt_path), tmp_ass, config.SUBTITLE_STYLE, width, height)

        vf = f"ass='{tmp_ass}'"

        result = subprocess.run(
            [
                FFMPEG, "-y",
                "-i", str(clip_path),
                "-vf", vf,
                "-c:v", "libx264",
                "-c:a", "copy",
                "-pix_fmt", "yuv420p",
                str(output_path),
            ],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            print(f"  FFmpeg error:\n{result.stderr[-500:]}")
            result.check_returncode()


def overlay_logo(clip_path: str, output_path: str):
    """Overlay logo in upper-right corner during first and last N seconds."""
    duration = _get_duration(clip_path)
    width, height = _get_resolution(clip_path)

    if duration >= 30:
        intro_dur = 10
        outro_dur = 10
    else:
        intro_dur = config.INTRO_DURATION
        outro_dur = config.OUTRO_DURATION
    outro_start = max(duration - outro_dur, intro_dur)

    # Scale logo to ~25% of video width
    logo_w = int(width * 0.25)
    margin = 20  # pixels from edge

    # Filter: scale logo, then overlay with enable expression for first/last N seconds
    filter_complex = (
        f"[1:v]scale={logo_w}:-1[logo];"
        f"[0:v][logo]overlay=W-w-{margin}:{margin}"
        f":enable='between(t,0,{intro_dur})+between(t,{outro_start:.3f},{duration:.3f})'"
    )

    result = subprocess.run(
        [
            FFMPEG, "-y",
            "-i", str(clip_path),
            "-i", str(config.LOGO_PATH),
            "-filter_complex", filter_complex,
            "-c:v", "libx264",
            "-c:a", "copy",
            "-pix_fmt", "yuv420p",
            str(output_path),
        ],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"  FFmpeg error:\n{result.stderr[-500:]}")
        result.check_returncode()


def assemble(clip_path: Path, srt_path: Path, output_dir: Path) -> Path:
    """Full assembly: burn subtitles, overlay logo, produce final clip."""
    # Step 1: Burn subtitles
    subtitled = output_dir / f"{clip_path.stem}_subtitled.mp4"
    print(f"  Burning subtitles into {clip_path.name}...")
    burn_subtitles(str(clip_path), str(srt_path), str(subtitled))

    # Step 2: Overlay logo
    final = output_dir / f"{clip_path.stem}_final.mp4"
    print(f"  Overlaying logo -> {final.name}")
    overlay_logo(str(subtitled), str(final))

    # Clean up intermediate file
    subtitled.unlink()

    return final
