"""Concatenate two videos into a single file before the rest of the pipeline runs."""

import subprocess
from pathlib import Path

import config

FFMPEG = config.FFMPEG


def stitch(video_a: Path, video_b: Path, output_path: Path, pause: float = 0.0) -> Path:
    """Concatenate video_a + video_b into output_path using the ffmpeg concat filter.

    The concat filter re-encodes (unlike the concat demuxer) so it tolerates
    inputs with mismatched codecs, resolutions, or framerates.

    If pause > 0, `pause` seconds of black frames with silent audio are
    inserted between video_a and video_b.
    """
    if pause > 0:
        filter_complex = (
            f"[0:v]tpad=stop_mode=add:stop_duration={pause}:color=black[v0];"
            f"[0:a]apad=pad_dur={pause}[a0];"
            "[v0][a0][1:v][1:a]concat=n=2:v=1:a=1[v][a]"
        )
    else:
        filter_complex = "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]"

    result = subprocess.run(
        [
            FFMPEG, "-y",
            "-i", str(video_a),
            "-i", str(video_b),
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "[a]",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            str(output_path),
        ],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"  FFmpeg error:\n{result.stderr[-500:]}")
        result.check_returncode()

    return output_path
