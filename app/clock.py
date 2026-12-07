"""Heure locale (fuseau configurable, Europe/Paris par défaut)."""
import os
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

FMT = "%Y-%m-%d %H:%M:%S"


def _tz():
    try:
        return ZoneInfo(os.environ.get("ETOILES_TZ", "Europe/Paris"))
    except ZoneInfoNotFoundError:
        return None


def now() -> datetime:
    """Date/heure locale, sans fuseau (naïve) pour comparaison simple."""
    tz = _tz()
    return datetime.now(tz).replace(tzinfo=None) if tz else datetime.now()


def today() -> date:
    return now().date()


def stamp(dt: datetime | None = None) -> str:
    return (dt or now()).strftime(FMT)


def parse(s: str) -> datetime:
    return datetime.strptime(s, FMT)
