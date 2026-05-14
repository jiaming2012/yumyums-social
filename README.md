# YumYums Video Pipeline

Turns raw kitchen footage into short, branded clips with subtitles and logo intro/outro.

## Prerequisites

- Python 3.9+
- FFmpeg (`brew install ffmpeg` if not installed)

## Setup

```bash
cd marketing/social
pip install -r requirements.txt
```

The Whisper model (~150MB) downloads automatically on first run.

## Usage

### Process a raw video

```bash
python pipeline.py input/kitchen_footage.mp4
```

This will:
1. Detect scene changes and split into 10–60 second clips
2. Transcribe each clip and generate subtitles
3. Add a 4-second logo intro and outro with fade effects
4. Output final clips to `output/`

### Process all videos in a directory

```bash
python pipeline.py input/
```

### Skip scene detection

If your footage is already cut into clips:

```bash
python pipeline.py --skip-split input/my_clip.mp4
```

## Configuration

Edit [config.py](config.py) to tune settings:

| Setting | Default | Description |
|---------|---------|-------------|
| `INTRO_DURATION` | 4 | Logo intro length in seconds |
| `OUTRO_DURATION` | 4 | Logo outro length in seconds |
| `MIN_CLIP_LENGTH` | 10 | Ignore scenes shorter than this |
| `MAX_CLIP_LENGTH` | 60 | Split scenes longer than this |
| `SCENE_THRESHOLD` | 30.0 | Scene detection sensitivity (lower = more sensitive) |
| `WHISPER_MODEL` | `base` | Whisper model size (`tiny`, `base`, `small`, `medium`, `large`) |
| `SUBTITLE_STYLE` | white, black outline | Font size, color, and positioning |

### Tips

- **Static camera footage** (common for kitchen cams) may need a lower `SCENE_THRESHOLD` — try 20 if you're getting too few clips.
- **Subtitle positioning** — adjust `MarginV` in `SUBTITLE_STYLE` if text overlaps the food.
- **Faster transcription** — use `tiny` model for quick previews, `small` for better accuracy.

## Project Structure

```
marketing/social/
├── pipeline.py        # CLI entry point
├── splitter.py        # Scene detection + clip extraction
├── transcriber.py     # Speech-to-text → SRT subtitles
├── assembler.py       # Subtitle burn-in, logo bumpers, concatenation
├── config.py          # All tunable settings
├── assets/
│   └── logo.jpg       # YumYums logo for intro/outro
├── input/             # Drop raw footage here
└── output/            # Final clips appear here
```
