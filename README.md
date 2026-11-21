# YumYums Video Pipeline

Turns raw kitchen footage into short, branded clips with burned-in subtitles and a logo overlay.

## Prerequisites

- Python 3.9+
- **FFmpeg with libass** — the subtitle burn-in step uses the `ass` filter, which Homebrew's
  plain `ffmpeg` formula does **not** ship. Install the full build:

  ```bash
  brew install ffmpeg-full
  ```

  `ffmpeg-full` is keg-only, so it is deliberately *not* linked into `/usr/local/bin` — that is why
  `config.py` hardcodes absolute paths to `/usr/local/opt/ffmpeg-full/bin/`. If your build lives
  elsewhere, edit `FFMPEG` and `FFPROBE` there. To check whether a build will work:

  ```bash
  /usr/local/opt/ffmpeg-full/bin/ffmpeg -filters | grep -w ass   # must print a line
  ```

  Running plain `ffmpeg` instead fails at step 3 with "No such filter: 'ass'".

## Setup

```bash
cd marketing/social
pip install -r requirements.txt
```

The Whisper model downloads automatically on first run and is cached in
`~/.cache/huggingface/hub/` (`base` ≈ 140 MB, `small` ≈ 470 MB, `large-v3` ≈ 3 GB).

## Usage

### Recommended workflow: transcribe → edit → render

Auto-transcription is the weakest link in this pipeline — Whisper mangles names, menu items, and
overlapping speech, and the kitchen/parking-lot audio it gets fed is rarely clean. The intended
workflow is therefore two passes, with you correcting the text in between:

```bash
# Pass 1 — transcribe only. Answer "y" at the prompt.
python pipeline.py input/my_clip.MOV
#   Generate subtitles only? (y/n): y
#   → writes input/my_clip.txt

# Edit input/my_clip.txt — fix the words, fix the timings, delete the junk.

# Pass 2 — render using your corrected text.
python pipeline.py --skip-split --script input/my_clip.txt input/my_clip.MOV
```

Every `.txt` in `input/` is a corrected script from a previous run — they double as examples of the
format and of the house voice.

### Script format

One subtitle per line, `start - end | text`:

```
00:00 - 00:05 | What's the rating?
00:05 - 00:07 | Want me to give it a 10?
00:07 - 00:09 | Be sure you ain't being nice.
```

- Times accept `m:ss`, `mm:ss`, or `h:mm:ss`. Fractional seconds are allowed (`0:05.5`).
- Lines starting with `#` are comments; blank lines are ignored.
- **Overlapping times are intentional and supported.** Two speakers talking over each other get two
  subtitles on screen at once — the later one sits at the bottom, the earlier one is pushed up above
  it. This is how the crosstalk in `jerk_chicken_cheesesteaks.txt` is handled.

### One-shot render (auto-transcribe)

Answering `n` at the prompt runs the whole pipeline with whatever Whisper produces:

```bash
python pipeline.py input/kitchen_footage.mp4
#   Generate subtitles only? (y/n): n
```

This will:
1. Detect scene changes and split into 10–60 second clips
2. Transcribe each clip into subtitles
3. Burn the subtitles in and overlay the YumYums logo, with the location line under it, in the
   top-right corner for the first and last few seconds
4. Write `{clip}_final.mp4` to `output/`

Intermediate clips and `.srt` files are deleted on the way out; only the `_final.mp4` survives.

### Process all videos in a directory

```bash
python pipeline.py input/
```

Only `*.mp4` is matched — `.MOV` and `.MP4` files are skipped by the directory glob. Pass those
individually.

### Skip scene detection

If your footage is already cut into clips:

```bash
python pipeline.py --skip-split input/my_clip.mp4
```

### Stitch two clips together

Concatenate two videos into one file before the rest of the pipeline runs. Order is preserved: positional input plays first, `--stitch` argument plays second.

```bash
python pipeline.py input/clip_a.mp4 --stitch input/clip_b.mp4
```

The stitched file is written to `input/{a}__{b}_stitched.mp4` and kept after the run so you can re-process without re-stitching.

Add `--pause SECONDS` to insert a black screen (with silent audio) between the two videos. Useful for a beat between scenes:

```bash
python pipeline.py input/clip_a.mp4 --stitch input/clip_b.mp4 --pause 1.5
```

How subtitles are handled depends on the mode:

| Mode | Behavior |
|------|----------|
| Default | The stitch boundary registers as a scene change, so the splitter typically separates `a` and `b` back into independent clips. Each gets its own auto-transcribed subtitles. |
| `--skip-split` | Whisper transcribes the full stitched file as one clip → one final video with subtitles spanning both halves. |
| `--script` | Pair with `--skip-split`; script timestamps must cover the full stitched duration. |
| Subtitles-only (`y` at prompt) | Whisper transcribes the stitched file directly → one editable `.txt` covering the whole duration. |

```bash
# Stitch and treat as one clip (single subtitle pass, single final video)
python pipeline.py input/a.mp4 --stitch input/b.mp4 --skip-split

# Stitch with a pre-written script (timestamps span both clips)
python pipeline.py input/a.mp4 --stitch input/b.mp4 --skip-split --script input/combined.txt
```

## Configuration

Edit [config.py](config.py) to tune settings:

| Setting | Default | Description |
|---------|---------|-------------|
| `FFMPEG` / `FFPROBE` | `/usr/local/opt/ffmpeg-full/bin/…` | Absolute paths to a libass-enabled FFmpeg |
| `INTRO_DURATION` | 4 | Seconds the logo stays on screen at the start |
| `OUTRO_DURATION` | 4 | Seconds the logo stays on screen at the end |
| `LOCATION_TEXT` | `📍 Forrestville Plaza, MD` | Location strip rendered directly under the logo, on the same timing. Set to `""` to hide it |
| `LOCATION_FONT` / `LOCATION_TEXT_COLOR` / `LOCATION_OUTLINE_COLOR` | Impact, light grey with a dark-blue outline | Styling for the location line |
| `LOCATION_BOX_COLOR` | `None` | Optional solid box behind the location line, e.g. `(11, 13, 135)`; `None` leaves it transparent |
| `LOCATION_SCALE` | 1.3 | Text size relative to "fits the logo width". Above 1 the line extends left of the logo (it stays right-aligned to it) |
| `EMOJI_FONT` | Apple Color Emoji | Color font used for any emoji in `LOCATION_TEXT` |
| `MIN_CLIP_LENGTH` | 10 | Ignore scenes shorter than this |
| `MAX_CLIP_LENGTH` | 60 | Split scenes longer than this |
| `SCENE_THRESHOLD` | 30.0 | Scene detection sensitivity (lower = more sensitive) |
| `WHISPER_MODEL` | `base` | Whisper model size (`tiny`, `base`, `small`, `medium`, `large-v3`) |
| `SUBTITLE_STYLE` | Impact 80, light grey on a solid dark-blue box | Full ASS style line — see the field comments in `config.py` |

Two behaviors are hardcoded rather than configurable:

- **Clips of 30 s or longer ignore `INTRO_DURATION`/`OUTRO_DURATION`** and show the logo for 10 s at
  each end instead ([assembler.py](assembler.py) `overlay_logo`).
- **The logo is scaled to 32.5% of the video width**, inset 20 px from the top-right corner. The
  location line sits flush beneath it, right-aligned to the logo's right edge; the whole badge is
  composed with Pillow into one PNG before ffmpeg overlays it. The text is sized to fit the logo
  width, then scaled by `LOCATION_SCALE`.

`INTRO_PATH` / `OUTRO_PATH` (`assets/intro.mp4`, `assets/outro.mp4`) are leftovers from an earlier
design that prepended bumper videos. Nothing reads them today — the logo is a corner overlay, not a
separate intro/outro card.

### Tips

- **Subtitle accuracy** — `base` is fast but weak on names, menu items, and crosstalk. Bump
  `WHISPER_MODEL` to `small` or `large-v3` for a better first draft, but still expect to correct the
  `.txt` by hand. Transcription is CPU-bound here; `large-v3` takes a few minutes per clip.
- **Static camera footage** (common for kitchen cams) may need a lower `SCENE_THRESHOLD` — try 20 if you're getting too few clips.
- **Scenes under `MIN_CLIP_LENGTH` are dropped, not merged.** If a 30 s video splits into a 20 s and
  an 8 s scene, the 8 s is silently thrown away. Use `--skip-split` when you want the whole file.
- **Subtitle positioning** — adjust `MarginV` in `SUBTITLE_STYLE` if text overlaps the food.
- **Rotated phone footage** is handled: `assembler.py` reads the rotation side-data so portrait
  `.MOV` files from iPhone get portrait-correct subtitle layout.

## Project Structure

```
marketing/social/
├── pipeline.py        # CLI entry point
├── splitter.py        # Scene detection + clip extraction
├── stitcher.py        # Concatenate two raw videos into one
├── transcriber.py     # Speech-to-text → SRT, and script .txt → SRT
├── assembler.py       # SRT → styled ASS, subtitle burn-in, logo overlay
├── config.py          # All tunable settings
├── assets/
│   ├── logo.jpg       # YumYums logo, overlaid top-right
│   ├── intro.mp4      # unused (see Configuration)
│   └── outro.mp4      # unused (see Configuration)
├── input/             # Drop raw footage here; corrected .txt scripts live here too
└── output/            # Final clips appear here as {name}_final.mp4
```
