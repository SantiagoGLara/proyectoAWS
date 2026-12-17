#!/usr/bin/env python3
"""Empaqueta v1 y v2 en archivos .zip listos para subir a AWS Elastic Beanstalk."""

import os
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = BASE_DIR / "dist"


def build_zip(version_dir: Path, out_zip: Path) -> None:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(version_dir):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for filename in files:
                if filename.endswith((".pyc", ".pyo")):
                    continue
                full_path = Path(root) / filename
                rel_path = full_path.relative_to(version_dir)
                zf.write(full_path, arcname=str(rel_path))
    print(f"Generado: {out_zip} ({out_zip.stat().st_size} bytes)")


def main() -> None:
    build_zip(BASE_DIR / "v1", DIST_DIR / "horariocheck-v1.zip")
    build_zip(BASE_DIR / "v2", DIST_DIR / "horariocheck-v2.zip")


if __name__ == "__main__":
    main()
