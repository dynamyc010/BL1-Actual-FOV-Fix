"""Packages the mod folder into `dist/fov_fix.sdkmod` (a zip with the folder at its root)."""

import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
MOD_DIR = ROOT / "fov_fix"
OUT = ROOT / "dist" / "fov_fix.sdkmod"

IGNORED_NAMES = {".DS_Store", "Thumbs.db"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}


def build() -> tuple[Path, int]:
    OUT.parent.mkdir(exist_ok=True)
    count = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(MOD_DIR.rglob("*")):
            if not file.is_file():
                continue
            if "__pycache__" in file.parts:
                continue
            if file.name in IGNORED_NAMES or file.suffix in IGNORED_SUFFIXES:
                continue
            zf.write(file, file.relative_to(ROOT).as_posix())
            count += 1
    return OUT, count


if __name__ == "__main__":
    out_path, file_count = build()
    print(f"Built {out_path} ({file_count} files)")
