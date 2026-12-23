"""Entrypoint serverless Vercel untuk aplikasi Flask.

File ini adalah WSGI callable (`app`) yang dipakai @vercel/python.
Semua rute website diarahkan ke file ini melalui `vercel.json`.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402

app = create_app()
