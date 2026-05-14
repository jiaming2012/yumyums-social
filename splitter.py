"""Step 1: Split raw footage into short clips using scene detection."""

import subprocess
import json
from pathlib import Path

from scenedetect import detect, ContentDetector

import config


def get_duration(video_path: str) -> float:
    """Get video duration in seconds via ffprobe."""
    result = subprocess.run(
        [
            config.FFPROBE, "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            str(video_path),
        ],
        capture_output=True, text=True,
    )
    info = json.loads(result.stdout)
    return float(info["format"]["duration"])


def detect_scenes(video_path: str) -> list[tuple[float, float]]:
    """Detect scene boundaries and return list of (start, end) in seconds."""
    scene_list = detect(str(video_path), ContentDetector(threshold=config.SCENE_THRESHOLD))

    scenes = []
    for scene in scene_list:
        start = scene[0].get_seconds()
        end = scene[1].get_seconds()
        duration = end - start

        if duration < config.MIN_CLIP_LENGTH:
            continue

        # Split long scenes into chunks
        if duration > config.MAX_CLIP_LENGTH:
            pos = start
            while pos < end:
                chunk_end = min(pos + config.MAX_CLIP_LENGTH, end)
                if chunk_end - pos >= config.MIN_CLIP_LENGTH:
                    scenes.append((pos, chunk_end))
                pos = chunk_end
        else:
            scenes.append((start, end))

    return scenes


def extract_clip(video_path: str, start: float, end: float, output_path: str):
    """Extract a clip from video using FFmpeg stream copy."""
    subprocess.run(
        [
            config.FFMPEG, "-y",
            "-ss", str(start),
            "-to", str(end),
            "-i", str(video_path),
            "-c", "copy",
            "-avoid_negative_ts", "make_zero",
            str(output_path),
        ],
        capture_output=True, check=True,
    )


def split(video_path: str, output_dir: Path | None = None) -> list[Path]:
    """Split a video into clips. Returns list of clip file paths."""
    video_path = Path(video_path)
    if output_dir is None:
        output_dir = config.OUTPUT_DIR

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = video_path.stem

    scenes = detect_scenes(video_path)

    if not scenes:
        # No scenes detected — treat the whole video as one clip
        duration = get_duration(video_path)
        if duration > config.MAX_CLIP_LENGTH:
            pos = 0.0
            while pos < duration:
                chunk_end = min(pos + config.MAX_CLIP_LENGTH, duration)
                if chunk_end - pos >= config.MIN_CLIP_LENGTH:
                    scenes.append((pos, chunk_end))
                pos = chunk_end
        else:
            scenes.append((0.0, duration))

    clips = []
    for i, (start, end) in enumerate(scenes):
        clip_path = output_dir / f"{stem}_clip_{i:03d}.mp4"
        print(f"  Extracting clip {i}: {start:.1f}s - {end:.1f}s -> {clip_path.name}")
        extract_clip(video_path, start, end, clip_path)
        clips.append(clip_path)

    return clips
