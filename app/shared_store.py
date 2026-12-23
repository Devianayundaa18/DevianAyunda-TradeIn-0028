"""Penyimpanan bersama untuk deploy serverless (Vercel + Vercel KV / Upstash Redis).

Masalah: di Vercel setiap instance fungsi punya filesystem `/tmp` sendiri, sehingga
database SQLite lokal tidak terlihat oleh instance lain (data pelanggan tidak muncul
di admin / sebaliknya).

Solusi: bila environment variable REST Redis/KV tersedia, seluruh berkas SQLite
disimpan sebagai nilai base64 di Redis (key `tradein:sqlite:v1`):
- sebelum request: unduh salinan terbaru dari KV ke `/tmp`;
- setelah request selesai (koneksi SQLite ditutup): unggah kembali berkas SQLite ke KV.

Env yang didukung (salah satu pasang):
- `KV_REST_API_URL` + `KV_REST_API_TOKEN` (integrasi Vercel KV)
- `UPSTASH_REDIS_REST_URL` + `UPSTASH_REDIS_REST_TOKEN` (integrasi Upstash for Redis)
Opsional: `KV_DB_KEY` untuk nama key (default `tradein:sqlite:v1`).
"""
from __future__ import annotations

import base64
import json
import os
import tempfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path

KEY_DEFAULT = "tradein:sqlite:v1"
_REQUEST_LOCK = threading.RLock()


def config() -> tuple[str, str] | None:
    url = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
    token = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
    if url and token:
        return url.rstrip("/"), token
    return None


def enabled() -> bool:
    return config() is not None


def _key() -> str:
    return os.environ.get("KV_DB_KEY", KEY_DEFAULT)


def _kv_get_value() -> str | None:
    """GET nilai string dari Redis REST. Mengembalikan None bila belum ada."""
    cfg = config()
    if not cfg:
        return None
    url, token = cfg
    req = urllib.request.Request(
        f"{url}/get/{urllib.parse.quote(_key(), safe='')}",
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    result = data.get("result") if isinstance(data, dict) else None
    if isinstance(result, str) and result:
        return result
    return None


def _kv_set_value(value: str) -> None:
    cfg = config()
    if not cfg:
        return
    url, token = cfg
    req = urllib.request.Request(
        f"{url}/set/{urllib.parse.quote(_key(), safe='')}",
        data=value.encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "text/plain; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def pull_db(dest: Path) -> bool:
    """Unduh database terbaru dari KV ke `dest`. False bila belum ada / gagal."""
    try:
        value = _kv_get_value()
        if not value:
            return False
        raw = base64.b64decode(value)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(dest.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
            os.replace(tmp, dest)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        # Bersihkan sidecar jurnal lama agar SQLite membaca berkas utama yang baru.
        for suffix in ("-wal", "-shm", "-journal"):
            side = Path(str(dest) + suffix)
            if side.exists():
                try:
                    side.unlink()
                except OSError:
                    pass
        return True
    except Exception:
        return False


def push_db(src: Path) -> bool:
    """Unggah berkas SQLite ke KV (base64). False bila gagal."""
    try:
        if not src.exists():
            return False
        raw = src.read_bytes()
        _kv_set_value(base64.b64encode(raw).decode("ascii"))
        return True
    except Exception:
        return False


def acquire_request_lock() -> None:
    if enabled():
        _REQUEST_LOCK.acquire()


def release_request_lock() -> None:
    if enabled():
        try:
            _REQUEST_LOCK.release()
        except RuntimeError:
            pass
