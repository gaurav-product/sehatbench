"""Save what is needed to reproduce a run (R8)."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from sehatbench import __version__


@dataclass
class RunInfo:
    model: str
    model_host: str
    judge_model: str
    judge_host: str
    judge_prompt: str
    data_hash: str
    data_dirs: list[str]
    filters: dict
    items: int
    temperature: float | None = 0
    self_judged: bool = False


def _now(now: datetime | None) -> datetime:
    return (now or datetime.now(timezone.utc)).replace(microsecond=0)


def make_run_dir(root: str | Path, model: str, now: datetime | None = None) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")
    base = Path(root) / f"{_now(now).strftime('%Y%m%d-%H%M%S')}-{slug}"
    path, n = base, 1
    while path.exists():
        n += 1
        path = base.with_name(f"{base.name}-{n}")
    path.mkdir(parents=True)
    return path


def write_meta(run_dir: Path, info: RunInfo, now: datetime | None = None) -> Path:
    meta = {
        "sehatbench_version": __version__,
        "created_at": _now(now).isoformat(),
        **asdict(info),
    }
    path = run_dir / "meta.json"
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
