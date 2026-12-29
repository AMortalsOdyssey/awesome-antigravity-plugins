"""Build bounded WebP previews from screenshots referenced by public plugin READMEs."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote, unquote, urlsplit
from zlib import crc32

from PIL import Image, ImageOps

if __package__:
    from .catalog import parse_catalog
else:
    from catalog import parse_catalog

ROOT = Path(__file__).resolve().parent.parent


class Screenshots(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        if tag != "img":
            return
        image = dict(attrs)
        src = image.get("src") or ""
        if not re.fullmatch(r"(?:\./)?[\w .%/()@+-]+\.(?:png|jpe?g|webp)", src, re.I):
            return
        path = unquote(urlsplit(src).path.removeprefix("./"))
        if path.startswith("/") or ".." in path.split("/") or path in self.paths:
            return
        if re.search(r"logo|icon|badge|avatar|shields|star[-_ ]?history|banner|sponsor|qrcode|buymeacoffee",
                     path + " " + (image.get("alt") or ""), re.I):
            return
        self.paths.append(path)


def save_preview(repo, path, target):
    result = subprocess.run(
        ["gh", "api", f"repos/{repo}/contents/{quote(path)}"], capture_output=True, timeout=18,
    )
    if result.returncode:
        return False
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or data.get("encoding") != "base64":
        return False
    content = base64.b64decode(data["content"])
    with Image.open(BytesIO(content), formats=("PNG", "JPEG", "WEBP")) as source:
        if source.width < 300 or source.height < 155 or source.width * source.height > 24_000_000:
            return False
        source.thumbnail((1440, 1000))
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".tmp")
        ImageOps.exif_transpose(source).convert("RGB").save(temp, format="WEBP", quality=84)
        temp.replace(target)
    return True


def render_repo(repo, out):
    previews = out / "assets/previews"
    readme = out / "readmes" / f"{repo}.json"
    if not readme.exists():
        return 0
    images = Screenshots()
    images.feed(json.loads(readme.read_text(encoding="utf-8")))
    manifest = {}
    for path in images.paths[:3]:
        name = f"{repo}/{crc32(path.encode())}.webp"
        try:
            if save_preview(repo, path, previews / name):
                manifest[path] = name
        except (OSError, ValueError, subprocess.TimeoutExpired, Image.DecompressionBombError):
            continue
    if manifest:
        index = previews / f"{repo}.json"
        temp = index.with_suffix(".tmp")
        temp.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        temp.replace(index)
    return len(manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    stats = json.loads((args.out / "assets/current.json").read_text(encoding="utf-8"))
    categories = {"Desktop tools", "Themes & languages", "Usage & quotas"}
    repos = {entry.github_repo for entry in parse_catalog(ROOT / "README.md")
             if entry.category in categories and entry.icon != "🔴"} & stats["repos"].keys()
    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = list(pool.map(partial(render_repo, out=args.out), sorted(repos)))
    print(f"Rendered {sum(counts)} gallery images for {sum(bool(n) for n in counts)} repositories")


if __name__ == "__main__":
    main()
