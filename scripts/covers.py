"""Create local 1200 × 630 Open Graph cards from the site's pixel panorama."""

from functools import lru_cache
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont

SITE = Path(__file__).resolve().parent.parent / "site"


@lru_cache
def background():
    image = Image.open(SITE / "sky.webp").convert("RGB")
    return image.resize((1200, 688), Image.Resampling.NEAREST).crop((0, 58, 1200, 688))


@lru_cache
def font(size):
    try:
        face = ImageFont.truetype(str(SITE / "geist-latin.woff2"), size)
        face.set_variation_by_name("Bold")
        return face
    except (OSError, ValueError):
        return ImageFont.load_default(size=size)


def render(target, title, subtitle):
    image = background().copy()
    draw = ImageDraw.Draw(image)
    title = re.sub(r"[^\x20-\x7e]+", " ", title).strip() or subtitle
    draw.text((600, 95), "Awesome Antigravity", font=font(34), anchor="mm", fill="#2856d9")
    lines = [title]
    if len(title) > 26:
        splits = [index for index, char in enumerate(title) if char == " "]
        if splits:
            index = min(splits, key=lambda i: abs(i - len(title) / 2))
            lines = [title[:index], title[index + 1:]]
    size = 80
    while size > 26 and max(draw.textlength(line, font(size)) for line in lines) > 1080:
        size -= 4
    draw.multiline_text((600, 243), "\n".join(lines), font=font(size), anchor="mm", align="center",
                        fill="#131f36", spacing=10)
    draw.text((600, 385), subtitle[:56], font=font(32), anchor="mm", fill="#283d5a")
    image.save(target, quality=89, subsampling=0)
