"""Shared candidate schema for the table, text and fusion systems.

Every system writes its output as JSON Lines, one Candidate per line, using
this module. Keeping a single schema means fusion and score.py never have to
know which system produced a record.

Conventions
-----------
- ``value`` is in whole pounds after scaling and with the sign applied.
  Example: a table cell "(1,234)" under a "£'000" header becomes
  value=-1234000.0, raw_value="(1,234)", scale=1000.
- ``period_end`` is an ISO date string, YYYY-MM-DD.
- ``raw_value`` and ``scale`` are kept so that score.py can work out how
  precisely the figure was stated (see ``stated_precision``). A narrative
  "£6.98m" has raw_value="6.98", scale=1_000_000, so it is precise to £10,000.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from pathlib import Path
from typing import Iterable, Iterator, Optional

SCHEMA_VERSION = "1.0"

# Must match metric_normalized in the gold standard.
METRICS = (
    "turnover",
    "profit_before_tax",
    "total_assets_less_current_liabilities",
    "net_assets",
)
SOURCES = ("table", "text", "fusion")
PERIOD_TYPES = ("duration", "instant")
UNITS = ("GBP",)
SCALES = (1, 1_000, 1_000_000, 1_000_000_000)

# Flags a system may attach. Fusion uses these for the RQ2 conflict log and
# for the unit/period-correction ablation.
KNOWN_FLAGS = {
    "conflict",            # table and text disagreed; table value kept
    "agreed",              # table and text agreed within tolerance
    "unit_from_text",      # unit filled in from narrative context
    "period_from_text",    # period filled in from narrative context
    "div_layout",          # value came from a rebuilt <div> layout table
}


def _check_iso_date(s: str) -> str:
    try:
        date.fromisoformat(s)
    except (TypeError, ValueError):
        raise ValueError(f"period_end must be YYYY-MM-DD, got {s!r}") from None
    return s


def stated_precision(raw_value: str, scale: int = 1) -> float:
    """Smallest unit (in pounds) to which the figure was stated.

    "16,937,774", scale 1        -> 1
    "1,234",      scale 1000     -> 1000
    "6.98",       scale 1e6      -> 10000
    "7",          scale 1e6      -> 1000000
    Empty or unparsable values return ``scale``, the most cautious reading
    a system could claim without the raw text.
    """
    if not raw_value:
        return float(scale)
    m = re.search(r"\d[\d,]*(?:\.(\d+))?", raw_value)
    if not m:
        return float(scale)
    decimals = len(m.group(1)) if m.group(1) else 0
    return float(scale) * (10.0 ** -decimals)


@dataclass
class Candidate:
    doc_id: str
    metric: str
    period_end: str
    value: float
    source: str
    unit: str = "GBP"
    period_type: Optional[str] = None
    raw_label: str = ""
    raw_value: str = ""
    scale: int = 1
    section: str = ""
    source_ref: str = ""
    evidence: str = ""
    confidence: float = 1.0
    flags: list[str] = field(default_factory=list)
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if not self.doc_id:
            raise ValueError("doc_id is required")
        if self.metric not in METRICS:
            raise ValueError(f"unknown metric {self.metric!r}; expected one of {METRICS}")
        if self.source not in SOURCES:
            raise ValueError(f"unknown source {self.source!r}; expected one of {SOURCES}")
        _check_iso_date(self.period_end)
        self.value = float(self.value)
        if not math.isfinite(self.value):
            raise ValueError("value must be a finite number")
        if self.unit not in UNITS:
            raise ValueError(f"unknown unit {self.unit!r}; expected one of {UNITS}")
        if self.period_type is not None and self.period_type not in PERIOD_TYPES:
            raise ValueError(f"unknown period_type {self.period_type!r}")
        if int(self.scale) not in SCALES:
            raise ValueError(f"scale must be one of {SCALES}, got {self.scale!r}")
        self.scale = int(self.scale)
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        unknown = set(self.flags) - KNOWN_FLAGS
        if unknown:
            raise ValueError(f"unknown flags {sorted(unknown)}")

    # The matching key used by fusion and by score.py.
    def key(self) -> tuple[str, str, str]:
        return (self.doc_id, self.metric, self.period_end)

    @property
    def precision(self) -> float:
        return stated_precision(self.raw_value, self.scale)

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    @classmethod
    def from_dict(cls, d: dict) -> "Candidate":
        allowed = {f.name for f in fields(cls)}
        extra = set(d) - allowed
        if extra:
            raise ValueError(f"unexpected fields {sorted(extra)}")
        return cls(**d)


def write_jsonl(path: str | Path, candidates: Iterable[Candidate]) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for c in candidates:
            fh.write(c.to_json() + "\n")
            n += 1
    return n


def read_jsonl(path: str | Path) -> Iterator[Candidate]:
    with Path(path).open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield Candidate.from_dict(json.loads(line))
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{path}:{lineno}: {exc}") from None
