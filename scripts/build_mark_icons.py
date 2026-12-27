"""The app mark, rasterised into every icon the home screen install needs.

    python scripts/build_mark_icons.py hygieia
    python scripts/build_mark_icons.py gaper

Swapping the mark is this one command, which is why the icons live at fixed paths rather than
under the mark's own name. Needs ImageMagick's `convert` on the path, at build time only: the
app itself ships the PNGs and depends on nothing.

The sources in web/assets/mark/*.svg are the drawings, in tokens so a page can theme them. What
gets baked here is deliberately not themed: an app icon sits on someone's home screen wallpaper,
not on our page, so it carries its own navy background and never a transparent one. iOS in
particular fills transparency with black and rounds the corners itself.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKS = ROOT / "web/assets/mark"
ICONS = ROOT / "web/assets/icons"

PAGE, ACCENT, INK = "#070D22", "#8FD3FF", "#FFFFFF"
# name, the source to use, the size
WANTED = [
    ("icon-192.png", "icon", 192),
    ("icon-512.png", "icon", 512),
    ("icon-maskable-512.png", "maskable", 512),
    ("apple-touch-icon.png", "icon", 180),   # iOS reads this one, not the manifest
    ("favicon-32.png", "icon", 32),
]


def baked(mark: str, safe_zone: bool) -> str:
    """The drawing with its tokens resolved, on its own square. safe_zone shrinks it for Android."""
    source = (MARKS / f"{mark}.svg").read_text(encoding="utf-8")
    body = source.split(">", 1)[1].rsplit("</svg>", 1)[0]
    body = (body.replace("var(--mark-accent, #8FD3FF)", ACCENT)
                .replace("var(--mark-page, #070D22)", PAGE)
                .replace("currentColor", INK))
    if safe_zone:
        # Android crops a maskable icon to whatever shape it likes, and only the middle 80% is
        # promised to survive. 0.68 keeps the mark inside that with room to spare
        body = f'<g transform="translate(32,32) scale(0.68) translate(-32,-32)">{body}</g>'
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="512" height="512">'
            f'<rect width="64" height="64" fill="{PAGE}"/>{body}</svg>')


def main(mark: str) -> None:
    if not (MARKS / f"{mark}.svg").exists():
        sys.exit(f"No mark called {mark}. There is: " + ", ".join(p.stem for p in MARKS.glob("*.svg")))
    ICONS.mkdir(parents=True, exist_ok=True)
    tmp = {kind: MARKS / f".{mark}-{kind}.tmp.svg" for kind in ("icon", "maskable")}
    tmp["icon"].write_text(baked(mark, safe_zone=False), encoding="utf-8")
    tmp["maskable"].write_text(baked(mark, safe_zone=True), encoding="utf-8")
    try:
        for name, kind, size in WANTED:
            out = ICONS / name
            subprocess.run(["convert", "-background", "none", str(tmp[kind]),
                            "-resize", f"{size}x{size}", "-strip", str(out)], check=True)
            print(f"  {name:26s} {size:>4}px")
        # the tab icon, one file for both themes. full bleed so it reads on a pale tab strip too
        (ICONS / "favicon.svg").write_text(baked(mark, safe_zone=False), encoding="utf-8")
        print(f"  {'favicon.svg':26s} vector")
    finally:
        for p in tmp.values():
            p.unlink(missing_ok=True)
    (ICONS / "WHICH-MARK.txt").write_text(
        f"{mark}\n\nRegenerate with: python scripts/build_mark_icons.py {mark}\n", encoding="utf-8")
    print(f"\nicons are now the {mark} mark")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "hygieia")
