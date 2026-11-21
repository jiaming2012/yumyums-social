from pathlib import Path

BASE_DIR = Path(__file__).parent

# FFmpeg binary — use ffmpeg-full for subtitle/drawtext support
FFMPEG = "/usr/local/opt/ffmpeg-full/bin/ffmpeg"
FFPROBE = "/usr/local/opt/ffmpeg-full/bin/ffprobe"

# Directories
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"
ASSETS_DIR = BASE_DIR / "assets"

# Logo / bumpers
LOGO_PATH = ASSETS_DIR / "logo.jpg"
INTRO_PATH = ASSETS_DIR / "intro.mp4"
OUTRO_PATH = ASSETS_DIR / "outro.mp4"
INTRO_DURATION = 4  # seconds
OUTRO_DURATION = 4  # seconds

# Location badge rendered directly under the logo (same on/off timing as the logo).
# Set LOCATION_TEXT to "" to disable. Emoji are rendered from EMOJI_FONT (color bitmap font).
LOCATION_TEXT = "📍 Forrestville Plaza, MD"
LOCATION_FONT = "Impact"                 # looked up the same way as the subtitle font
LOCATION_TEXT_COLOR = (235, 235, 237)    # light grey, matches subtitle text
LOCATION_BOX_COLOR = None                # box behind the text, e.g. (11, 13, 135); None = transparent
LOCATION_OUTLINE_COLOR = (11, 13, 135)   # text outline (keeps it legible over footage when the box is transparent)
LOCATION_OUTLINE_WIDTH = 0.08            # outline thickness as a fraction of the font size
LOCATION_SCALE = 1.3                     # text size relative to "fits the logo width"; >1 lets it extend left of the logo
EMOJI_FONT = "/System/Library/Fonts/Apple Color Emoji.ttc"

# Clip splitting
MIN_CLIP_LENGTH = 10   # seconds — ignore shorter scenes
MAX_CLIP_LENGTH = 60   # seconds — cap for social media
SCENE_THRESHOLD = 30.0 # PySceneDetect ContentDetector threshold

# Subtitles
WHISPER_MODEL = "base"
# ASS Style line format (positional):
# Name, Fontname, Fontsize, PrimaryColour, SecondaryColour,
# OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut,
# ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow,
# Alignment, MarginL, MarginR, MarginV, Encoding
SUBTITLE_STYLE = (
    "Default,"          # Name
    "Impact,80,"        # Fontname, Fontsize (relative to PlayResY)
    "&H00EDEBEB,"       # PrimaryColour  — light grey text (#EBEBED in BGR)
    "&H00000000,"       # SecondaryColour
    "&H00870D0B,"       # OutlineColour  — dark blue box fill (#0B0D87 in BGR)
    "&H00000000,"       # BackColour     — shadow color
    "-1,0,0,0,"         # Bold, Italic, Underline, StrikeOut
    "100,100,0,0,"      # ScaleX, ScaleY, Spacing, Angle
    "3,4,0,"            # BorderStyle(3=opaque box), Outline(box padding), Shadow
    "2,"                # Alignment      — bottom center
    "10,10,120,"        # MarginL, MarginR, MarginV
    "1"                 # Encoding
)
