"""Utilitas waktu: semua waktu disimpan dan ditampilkan dalam WITA (UTC+8)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

WITA = timezone(timedelta(hours=8))
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def now_wita() -> datetime:
    return datetime.now(WITA).replace(microsecond=0)


def iso_wita(dt: datetime | None = None) -> str:
    dt = dt or now_wita()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WITA)
    return dt.astimezone(WITA).isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WITA)
    return dt.astimezone(WITA)


def format_wita(value, with_time: bool = True) -> str:
    """Format ISO / datetime menjadi '23 Des 2026, 14.05 WITA'."""
    if not value:
        return "-"
    dt = parse_iso(value) if isinstance(value, str) else value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WITA)
    dt = dt.astimezone(WITA)
    out = f"{dt.day} {BULAN[dt.month - 1]} {dt.year}"
    if with_time:
        out += f", {dt.hour:02d}.{dt.minute:02d} WITA"
    return out


def parse_local_input(value: str) -> datetime | None:
    """Parse nilai <input type=datetime-local> sebagai waktu WITA."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WITA)
    return dt.astimezone(WITA)


def to_datetime_local(value: str) -> str:
    """Format ISO menjadi nilai untuk input datetime-local (WITA)."""
    dt = parse_iso(value)
    return dt.strftime("%Y-%m-%dT%H:%M")


def min_schedule_local() -> str:
    return now_wita().strftime("%Y-%m-%dT%H:%M")
