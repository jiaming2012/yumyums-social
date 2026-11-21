"""Step 3-5: Burn subtitles, overlay logo, and produce final clips."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import ImageFont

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
    """Get display width and height, accounting for rotation metadata."""
    info = _probe(video_path)
    stream = info["streams"][0]
    w, h = int(stream["width"]), int(stream["height"])
    rotation = 0
    for sd in stream.get("side_data_list", []):
        if "rotation" in sd:
            rotation = abs(int(sd["rotation"]))
            break
    if rotation in (90, 270):
        w, h = h, w
    return w, h


def _seconds_to_ass(seconds: float) -> str:
    """Format seconds as an ASS timestamp: H:MM:SS.cc

    ASS counts the fraction in CENTIseconds, not milliseconds. Feeding libass an
    SRT-style '00:00:01.399' makes it read 399 centiseconds and render the cue at
    1 + 3.99 = 4.99s, which silently scrambles every cue whose time is not a whole
    second — often inverting start/end so the cue never appears at all.
    """
    seconds = max(seconds, 0.0)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs == 100:            # rounding carried into the next second
        cs = 0
        s += 1
        if s == 60:
            s = 0
            m += 1
            if m == 60:
                m = 0
                h += 1
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def _ts_to_seconds(ts: str) -> float:
    """Parse an SRT/ASS timestamp like '00:00:49.000' into seconds."""
    parts = ts.split(":")
    return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])


def _load_font(name: str, size: int) -> ImageFont.FreeTypeFont:
    """Load a TrueType font by name for text measurement."""
    search_dirs = [
        Path("/System/Library/Fonts/Supplemental"),
        Path("/System/Library/Fonts"),
        Path("/Library/Fonts"),
        Path.home() / "Library/Fonts",
    ]
    for d in search_dirs:
        for pattern in (f"{name}.ttf", f"{name}.TTF", f"{name}.otf"):
            path = d / pattern
            if path.exists():
                return ImageFont.truetype(str(path), size)
    raise FileNotFoundError(f"Font '{name}' not found in system font directories")


def _pixel_wrap(text: str, font: ImageFont.FreeTypeFont, max_px: int) -> list[str]:
    """Word-wrap text based on actual pixel width measured by Pillow."""
    words = text.split()
    if not words:
        return [text]
    lines = []
    current = words[0]
    for word in words[1:]:
        test = f"{current} {word}"
        w = font.getbbox(test)[2] - font.getbbox(test)[0]
        if w <= max_px:
            current = test
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _srt_to_ass(srt_path: Path, ass_path: Path, style: str, play_res_x: int, play_res_y: int):
    """Convert an SRT file to ASS with an embedded style for reliable rendering."""
    srt_text = srt_path.read_text(encoding="utf-8").strip()

    # Parse style fields
    style_fields = style.split(",")
    font_name = style_fields[1].strip()    # Fontname
    font_size = int(style_fields[2])       # Fontsize
    outline = int(style_fields[16])        # Outline (doubles as box padding)
    margin_l = int(style_fields[19])       # MarginL
    margin_r = int(style_fields[20])       # MarginR
    base_margin = int(style_fields[21])    # MarginV

    # -- Pixel-accurate text measurement via Pillow --
    font = _load_font(font_name, font_size)
    # Use actual glyph bounding box (not line metrics, which include extra leading)
    glyph_bbox = font.getbbox("AÁgyjpq|WËMÑ")    # chars with max ascenders/descenders
    glyph_height = glyph_bbox[3] - glyph_bbox[1]
    box_height = glyph_height + 2 * outline        # opaque box around one line
    line_gap = 2 * (outline + 4)                    # visible gap between separate subtitle entries
    intra_step = box_height                        # lines within same SRT entry: boxes touch
    inter_step = box_height + line_gap             # lines from different entries: gap between

    # Available width for text inside the opaque box
    avail_px = play_res_x - margin_l - margin_r - 2 * outline

    # Parse SRT blocks and pixel-wrap text so every visual line is explicit.
    parsed = []
    for block in srt_text.split("\n\n"):
        lines = block.strip().splitlines()
        if len(lines) < 3:
            continue
        ts = lines[1].replace(",", ".")
        parts = ts.split(" --> ")
        start_str = parts[0].strip()
        end_str = parts[1].strip()
        raw_text = " ".join(l.strip() for l in lines[2:])
        wrapped = _pixel_wrap(raw_text, font, avail_px)
        parsed.append({
            "start_str": _seconds_to_ass(_ts_to_seconds(start_str)),
            "end_str": _seconds_to_ass(_ts_to_seconds(end_str)),
            "start_sec": _ts_to_seconds(start_str),
            "end_sec": _ts_to_seconds(end_str),
            "lines": wrapped,
        })

    parsed.sort(key=lambda e: e["start_sec"])

    # -- Overlap stacking --
    # When subtitles overlap in time the earlier one is pushed up so the
    # later one appears below it.  Different layers prevent libass collision
    # detection from overriding the explicit MarginV values.
    for evt in parsed:
        overlapping = [
            e for e in parsed
            if e is evt or (e["start_sec"] < evt["end_sec"] and e["end_sec"] > evt["start_sec"])
        ]
        overlapping.sort(key=lambda e: e["start_sec"])
        position = next(k for k, e in enumerate(overlapping) if e is evt)
        below_entries = overlapping[position + 1:]
        below_height = sum(
            len(e["lines"]) * intra_step for e in below_entries
        ) + len(below_entries) * line_gap  # add gap between each separate entry
        evt["overlap_offset"] = below_height
        evt["layer"] = position

    # -- Generate ASS dialogue events --
    # Each visual line is its own Dialogue with {\q2} (no auto-wrap) so the
    # renderer cannot add extra line breaks that would invalidate our spacing.
    events = []
    for evt in parsed:
        for i, text in enumerate(reversed(evt["lines"])):
            margin_v = base_margin + i * intra_step + evt["overlap_offset"]
            events.append(
                f"Dialogue: {evt['layer']},{evt['start_str']},{evt['end_str']},"
                f"Default,,0,0,{margin_v},,{{\\q2}}{text}"
            )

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

    # Scale logo to ~32.5% of video width
    logo_w = int(width * 0.325)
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
