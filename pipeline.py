#!/usr/bin/env python3
"""
YumYums Video Pipeline MVP

Usage:
    python pipeline.py input/raw_footage.mp4                            # Auto-transcribe (prompts for subtitles-only)
    python pipeline.py --script input/script.txt input/footage.mp4      # Use your own script
    python pipeline.py --skip-split input/clip1.mp4                     # Skip scene detection
    python pipeline.py input/a.mp4 --stitch input/b.mp4                 # Stitch a+b, then run pipeline on result

Script format (one line per subtitle):
    0:00 - 0:05 | What's the rating?
    0:05 - 0:07 | Want me to give it a 10?
    0:07 - 0:09 | Be sure you ain't being nice.
"""

import argparse
import sys
from pathlib import Path

import config
import splitter
import transcriber
import assembler
import stitcher


def process_video(video_path: Path, skip_split: bool = False, script_path: Path | None = None) -> list[Path]:
    """Run the full pipeline on a single video file."""
    print(f"\n{'='*60}")
    print(f"Processing: {video_path.name}")
    print(f"{'='*60}")

    output_dir = config.OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Split into clips
    if skip_split:
        print("\n[1/3] Skipping split — using input as clip")
        clips = [video_path]
    else:
        print("\n[1/3] Detecting scenes and splitting...")
        clips = splitter.split(video_path, output_dir)
        print(f"  Found {len(clips)} clip(s)")

    # Step 2: Generate subtitles
    print("\n[2/3] Generating subtitles...")
    srt_files = []
    for clip in clips:
        srt_path = (output_dir / clip.name).with_suffix(".srt")
        if script_path:
            print(f"  Using script: {script_path.name}")
            srt = transcriber.script_to_srt(script_path, srt_path)
        else:
            srt = transcriber.transcribe(clip)
        srt_files.append(srt)

    # Step 3: Assemble final clips (subtitles + logo overlay)
    print("\n[3/3] Assembling final clips...")
    finals = []
    for clip, srt in zip(clips, srt_files):
        final = assembler.assemble(clip, srt, output_dir)
        finals.append(final)

    # Clean up intermediate clips and SRT files
    for clip in clips:
        if clip.parent == output_dir and "_clip_" in clip.name:
            clip.unlink(missing_ok=True)
    for srt in srt_files:
        srt.unlink(missing_ok=True)

    return finals


def main():
    parser = argparse.ArgumentParser(description="YumYums Video Pipeline MVP")
    parser.add_argument("input", type=Path, help="Video file or directory of MP4 files")
    parser.add_argument("--skip-split", action="store_true",
                        help="Skip scene detection, treat input files as pre-cut clips")
    parser.add_argument("--script", type=Path, default=None,
                        help="Path to a script file for subtitles (instead of auto-transcription)")
    parser.add_argument("--stitch", type=Path, default=None, metavar="SECOND_VIDEO",
                        help="Concatenate input + SECOND_VIDEO into one file, then run the pipeline on the result")
    parser.add_argument("--pause", type=float, default=0.0, metavar="SECONDS",
                        help="When stitching, hold the last frame of the first video for SECONDS before the second starts (default: 0)")
    args = parser.parse_args()

    if not args.input.exists():
        print(f"Error: {args.input} does not exist", file=sys.stderr)
        sys.exit(1)

    if args.script and not args.script.exists():
        print(f"Error: Script file {args.script} does not exist", file=sys.stderr)
        sys.exit(1)

    if args.stitch:
        if args.input.is_dir():
            print("Error: --stitch requires a single video file as input, not a directory", file=sys.stderr)
            sys.exit(1)
        if not args.stitch.exists():
            print(f"Error: Stitch file {args.stitch} does not exist", file=sys.stderr)
            sys.exit(1)
        stitched_path = config.INPUT_DIR / f"{args.input.stem}__{args.stitch.stem}_stitched.mp4"
        config.INPUT_DIR.mkdir(parents=True, exist_ok=True)
        pause_msg = f" with {args.pause:.2f}s black-screen pause" if args.pause > 0 else ""
        print(f"\nStitching {args.input.name} + {args.stitch.name}{pause_msg} -> {stitched_path.name}")
        stitcher.stitch(args.input, args.stitch, stitched_path, pause=args.pause)
        args.input = stitched_path

    # Collect input files
    if args.input.is_dir():
        videos = sorted(args.input.glob("*.mp4"))
        if not videos:
            print(f"Error: No MP4 files found in {args.input}", file=sys.stderr)
            sys.exit(1)
    else:
        videos = [args.input]

    # Ask if user wants subtitles only (skip if a script is already provided)
    if not args.script:
        answer = input("\nGenerate subtitles only? (y/n): ").strip().lower()
    else:
        answer = "n"
    if answer in ("y", "yes"):
        print("\n[Subtitles only mode]")
        for video in videos:
            print(f"  Transcribing {video.name}...")
            srt_path = transcriber.transcribe(video)
            # Convert SRT to editable script format
            txt_path = video.with_suffix(".txt")
            lines = []
            srt_lines = srt_path.read_text(encoding="utf-8").strip().splitlines()
            i = 0
            while i < len(srt_lines):
                # Skip index line
                i += 1
                if i >= len(srt_lines):
                    break
                # Parse timestamp line: "00:00:01,000 --> 00:00:05,000"
                ts_line = srt_lines[i]
                i += 1
                # Collect text lines until blank
                text_parts = []
                while i < len(srt_lines) and srt_lines[i].strip():
                    text_parts.append(srt_lines[i].strip())
                    i += 1
                i += 1  # skip blank line
                # Convert SRT timestamps to simple format
                parts = ts_line.split(" --> ")
                start = parts[0].replace(",", ".")
                end = parts[1].replace(",", ".")
                # Simplify timestamps: strip leading zeros
                start = start.lstrip("0").lstrip(":") or "0:00"
                end = end.lstrip("0").lstrip(":") or "0:00"
                # Ensure m:ss format at minimum
                if ":" not in start:
                    start = "0:" + start.split(".")[0].zfill(2)
                else:
                    start = start.split(".")[0]
                if ":" not in end:
                    end = "0:" + end.split(".")[0].zfill(2)
                else:
                    end = end.split(".")[0]
                text = " ".join(text_parts)
                lines.append(f"{start} - {end} | {text}")
            txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            srt_path.unlink(missing_ok=True)
            print(f"  Saved {txt_path}")
        print(f"\nDone! Edit the .txt file(s), then re-run with --script to use them.")
        sys.exit(0)

    # Process each video
    all_finals = []
    for video in videos:
        finals = process_video(video, skip_split=args.skip_split, script_path=args.script)
        all_finals.extend(finals)

    # Summary
    print(f"\n{'='*60}")
    print(f"Done! {len(all_finals)} final clip(s) in {config.OUTPUT_DIR}/")
    print(f"{'='*60}")
    for f in all_finals:
        print(f"  {f.name}")


if __name__ == "__main__":
    main()
