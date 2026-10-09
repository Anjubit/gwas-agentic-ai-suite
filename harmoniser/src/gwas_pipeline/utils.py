from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slugify(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    clean = re.sub(r"_+", "_", clean).strip("._")
    return clean or "run"


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

