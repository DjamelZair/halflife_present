"""The app mark, rasterised into every icon the home screen install needs.

    python scripts/build_mark_icons.py cross

Swapping the mark is this one command, which is why the icons live at fixed paths rather than
under the mark's own name.

Rasterising goes through Chrome (scripts/rasterise.mjs), not ImageMagick. ImageMagick's svg
delegate here is rsvg-convert, which is not installed, so it falls back to its own MSVG renderer,
and that renderer ignores <mask> without saying so. The cross mark is a cross with the bowl of
Hygieia masked out of it, and under ImageMagick it came out a solid cross with no bowl at all,
at every size, silently. Build time only: the app ships the PNGs and depends on none of this.

The source in web/assets/mark/ is the drawing, in a token so a page can theme it. What gets baked
here is deliberately not themed: an app icon sits on someone's home screen wallpaper, not on our
page, so it carries its own navy background and never a transparent one. iOS in particular fills
transparency with black and rounds the corners itself. Because the emblem is a hole rather than a
second colour, the navy behind the cross is also what shows through the bowl.
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKS = ROOT / "web/assets/mark"
ICONS = ROOT / "web/assets/icons"

# the dark theme's page and mark blue, because the baked icon is always the dark one
PAGE, MARK = "#070D22", "#7FC4FF"
# name, whether it needs Android's safe zone, the size
WANTED = [
    ("icon-192.png", False, 192),
    ("icon-512.png", False, 512),
    ("icon-maskable-512.png", True, 512),
    ("apple-touch-icon.png", False, 180),   # iOS reads this one, not the manifest
    ("favicon-32.png", False, 32),
]


def baked(mark: str, safe_zone: bool) -> str:
    """The drawing with its token resolved, on its own square."""
    source = (MARKS / f"{mark}.svg").read_text(encoding="utf-8")
    box = re.search(r'viewBox="0 0 (\d+) (\d+)"', source)
    if not box or box.group(1) != box.group(2):
        sys.exit(f"{mark}.svg needs a square viewBox starting at 0 0")
    side = int(box.group(1))
    body = source.split(">", 1)[1].rsplit("</svg>", 1)[0]
    body = re.sub(r"var\(--mark,\s*#[0-9A-Fa-f]{6}\)", MARK, body)
    if safe_zone:
        # Android crops a maskable icon to whatever shape it likes, and only the middle 80% is
        # promised to survive. 0.68 keeps the mark inside that with room to spare. the mask's
        # content is in the referencing path's user space, so scaling the group scales both
        middle = side / 2
        body = (f'<g transform="translate({middle},{middle}) scale(0.68) '
                f'translate(-{middle},-{middle})">{body}</g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}">'
            f'<rect width="{side}" height="{side}" fill="{PAGE}"/>{body}</svg>')


def main(mark: str) -> None:
    if not (MARKS / f"{mark}.svg").exists():
        sys.exit(f"No mark called {mark}. There is: " + ", ".join(p.stem for p in MARKS.glob("*.svg")))
    ICONS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as box:
        sources = {}
        for safe_zone in (False, True):
            path = Path(box) / f"{mark}-{'maskable' if safe_zone else 'icon'}.svg"
            path.write_text(baked(mark, safe_zone), encoding="utf-8")
            sources[safe_zone] = path
        jobs = [{"svg": str(sources[safe_zone]), "out": str(ICONS / name), "size": size}
                for name, safe_zone, size in WANTED]
        subprocess.run(["node", str(ROOT / "scripts/rasterise.mjs")],
                       input=json.dumps(jobs), text=True, check=True)
    # the tab icon, one file for both themes. full bleed so it reads on a pale tab strip too
    (ICONS / "favicon.svg").write_text(baked(mark, safe_zone=False), encoding="utf-8")
    print(f"  {'favicon.svg':26s} vector")
    (ICONS / "WHICH-MARK.txt").write_text(
        f"{mark}\n\nRegenerate with: python scripts/build_mark_icons.py {mark}\n", encoding="utf-8")
    print(f"\nicons are now the {mark} mark")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cross")
