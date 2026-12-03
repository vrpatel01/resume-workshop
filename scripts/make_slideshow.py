"""Builds the animated tour shown at the top of README.md from the demo screenshots.

    python scripts/make_screenshots.py     # retake the screenshots first, if the screens changed
    python scripts/make_slideshow.py       # then rebuild docs/screenshots/tour.gif

For another site (a portfolio, say) that wants a small animated WebP and a still frame instead of the GIF:

    python scripts/make_slideshow.py --webp tour.webp --still tour-still.webp

The WebP plays three times and then rests on the draft editor; the still is that same frame, for people who ask their system
to reduce motion.

It only reads the PNGs in docs/screenshots/ (which come from the fictional demo data) and adds a caption under each one.
It never touches workspace/. Needs Pillow (installed with reportlab's dependencies, or `pip install pillow`).
"""
from __future__ import annotations

import argparse
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots"
OUT = SHOTS / "tour.gif"

WIDTH, HEIGHT, BAR = 1000, 720, 58          # frame size and the caption strip at the bottom
SECONDS_PER_SLIDE = 3.2
BACKGROUND, BAR_COLOUR, TITLE_COLOUR, TEXT_COLOUR = "#0e1513", "#1f2937", "#ffffff", "#cbd5e1"

# (png file, caption title, caption sentence) in tour order
SLIDES = [
    ("01-overview.png", "Overview", "Pick up where you left off: your draft, what is decided, what is open."),
    ("02-review-wording.png", "Review wording", "One achievement at a time. Choose a wording by number, edit it, or skip."),
    ("03-draft-editor.png", "Draft editor", "Edit on the left. The right side is the real PDF, rebuilt with every check."),
    ("04-templates.png", "Templates", "Compare layouts on the same sample, then apply one without changing a word."),
    ("05-source-library.png", "Source library", "Your master source, drafts and past resumes, all in one place."),
    ("06-owner-questions.png", "Owner questions", "The facts only you know, asked once, with the reason each one matters."),
    ("07-on-a-phone.png", "On a phone", "The same screens adapt to a small display."),
]

FONT_CANDIDATES = (
    ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/segoeui.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"),
)


def load_fonts(title_size: int = 22, text_size: int = 18):
    for bold, regular in FONT_CANDIDATES:
        if Path(bold).is_file() and Path(regular).is_file():
            return ImageFont.truetype(bold, title_size), ImageFont.truetype(regular, text_size)
    return ImageFont.load_default(title_size), ImageFont.load_default(text_size)


def frame(png: Path, title: str, sentence: str, fonts) -> Image.Image:
    shot = Image.open(png).convert("RGB")
    room_w, room_h = WIDTH, HEIGHT - BAR
    scale = min(room_w / shot.width, room_h / shot.height)
    shot = shot.resize((round(shot.width * scale), round(shot.height * scale)), Image.LANCZOS)
    canvas = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    canvas.paste(shot, ((room_w - shot.width) // 2, (room_h - shot.height) // 2))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, HEIGHT - BAR, WIDTH, HEIGHT], fill=BAR_COLOUR)
    title_font, text_font = fonts
    draw.text((24, HEIGHT - BAR + 15), title, font=title_font, fill=TITLE_COLOUR)
    left = 24 + draw.textlength(title, font=title_font) + 18
    draw.text((left, HEIGHT - BAR + 18), sentence, font=text_font, fill=TEXT_COLOUR)
    return canvas


def webp_bytes(frames: list[Image.Image], quality: int, loop: int) -> bytes:
    buffer = io.BytesIO()
    frames[0].save(buffer, "WEBP", save_all=True, append_images=frames[1:], duration=int(SECONDS_PER_SLIDE * 1000), loop=loop,
                   quality=quality, method=6)
    return buffer.getvalue()


def make_webp(frames: list[Image.Image], webp: Path | None, still: Path | None) -> None:
    """Animated WebP (three plays, then it rests on the draft editor) and that last frame as a still image."""
    rest = [i for i, (name, _, _) in enumerate(SLIDES) if name.startswith("03-")][0]
    ordered = frames[:rest] + frames[rest + 1:] + [frames[rest]]
    if webp:
        quality = 60
        data = webp_bytes(ordered, quality, loop=3)
        while len(data) > 190_000 and quality > 20:   # stay inside a 200 KB budget
            quality -= 5
            data = webp_bytes(ordered, quality, loop=3)
        webp.write_bytes(data)
        print(f"saved {webp} ({len(data) // 1024} KB, quality {quality})")
    if still:
        frames[rest].save(still, "WEBP", quality=80, method=6)
        print(f"saved {still} ({still.stat().st_size // 1024} KB)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the animated tour from the demo screenshots.")
    parser.add_argument("--webp", type=Path, help="also write an animated WebP here")
    parser.add_argument("--still", type=Path, help="also write the draft-editor frame as a still WebP here")
    args = parser.parse_args()
    fonts = load_fonts()
    frames = []
    for name, title, sentence in SLIDES:
        path = SHOTS / name
        if not path.is_file():
            raise SystemExit(f"missing {path.name}: run scripts/make_screenshots.py first")
        frames.append(frame(path, title, sentence, fonts))
    if args.webp or args.still:
        make_webp(frames, args.webp, args.still)
        return 0
    # one shared palette keeps colours steady between slides and the file small
    sheet = Image.new("RGB", (WIDTH, HEIGHT * len(frames)))
    for i, f in enumerate(frames):
        sheet.paste(f, (0, HEIGHT * i))
    palette = sheet.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    slides = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    slides[0].save(OUT, save_all=True, append_images=slides[1:], duration=int(SECONDS_PER_SLIDE * 1000), loop=0,
                   optimize=True, disposal=1)
    print(f"saved docs/screenshots/{OUT.name} ({OUT.stat().st_size // 1024} KB, {len(slides)} slides)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
