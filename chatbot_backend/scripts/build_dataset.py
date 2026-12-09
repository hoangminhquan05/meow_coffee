"""Sinh dataset bước 7 → dataset/train.jsonl, val.jsonl, manifest.json, review_*.csv.

    .venv\\Scripts\\python.exe scripts\\build_dataset.py
Không đụng Firebase (dùng menu chụp sẵn fixtures/menu_snapshot.json).
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from datagen.build import main  # noqa: E402

main()
