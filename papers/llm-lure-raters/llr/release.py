"""Read the public release of the human-rated sample (answer key, rating sheets, published results).

Purpose
-------
Every input of this paper is a file of the public release of the earlier study. This module is the
only place that knows where those files are and what a valid one looks like. It re-implements the
registered derivation of labels from that study's protocol instead of importing its scripts, so
that the reproduction check in ``scripts/g1_adequacy.py`` is a second implementation and not a
call into the first.

Inputs:  files under ``papers/lure-broadcast/release_repo`` (read-only).
Outputs: plain dictionaries and tuples; nothing is written.
Failure modes: every loader raises ``ValueError`` on a malformed file (unknown answer value, a
missing, duplicated or extra row, an unknown stratum). Nothing is repaired or defaulted, because a
silently dropped row would change a design weight.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
RELEASE_ROOT = REPO_ROOT / "papers" / "lure-broadcast" / "release_repo"
_PAPER = Path("papers") / "lure-broadcast"
ANSWER_KEY = _PAPER / "results" / "annotation_v2" / "answer_key.json"
TIER = _PAPER / "results" / "annotation_v2" / "tier.json"
EVALUATION = _PAPER / "results" / "annotation_v2" / "evaluation.json"
SHEET_TEMPLATE = "ratings_{rater}.csv"
SHEET_DIR = _PAPER / "data"

SHEET_HEADER = ("row_id", "name", "symbol", "destination", "call_to_action", "cta_language",
                "purpose", "notes")
# The answer vocabulary of the rater protocol (version 2.2 of the released instructions).
VOCABULARY = {
    "destination": ("yes", "no", "unclear"),
    "call_to_action": ("yes", "no", "unclear"),
    "purpose": ("solicit", "name", "unclear"),
}
BANDS = ("strong", "weak", "none")  # detector band; the first component of a stratum name
FLAGGED_BAND = "strong"
STRATUM_SEPARATOR = "|"


@dataclass(frozen=True)
class Row:
    """One sampled contract as the answer key describes it (no address, no strings)."""

    row_id: str
    chain: str
    stratum: str
    band: str


@dataclass(frozen=True)
class Design:
    """The sampling design: sampled rows and the population size of every stratum."""

    rows: dict[str, Row]
    population: dict[tuple[str, str], int]  # (chain, stratum) -> N_h

    def stratum_of(self, row_id: str) -> tuple[str, str]:
        row = self.rows[row_id]
        return (row.chain, row.stratum)


def sha256(path: Path) -> str:
    """SHA-256 of a file, hex."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def band_of(stratum: str) -> str:
    """Detector band of a stratum name such as ``none|200-600``. Raises on an unknown band."""
    band = stratum.split(STRATUM_SEPARATOR, 1)[0]
    if band not in BANDS:
        raise ValueError(f"stratum {stratum!r} has no known detector band")
    return band


def load_design(release_root: Path = RELEASE_ROOT) -> Design:
    """Load the answer key into a :class:`Design`.

    Raises ``ValueError`` if a row's recorded band contradicts its stratum name, if a sampled
    stratum has no population entry, or if a stratum holds more sampled rows than its population.
    """
    key = json.loads((release_root / ANSWER_KEY).read_text(encoding="utf-8"))
    population: dict[tuple[str, str], int] = {}
    for chain, block in key["chains"].items():
        for stratum, size in block["population_by_stratum"].items():
            band_of(stratum)
            if not isinstance(size, int) or size <= 0:
                raise ValueError(f"population of {chain}/{stratum} is not a positive integer")
            population[(chain, stratum)] = size
    rows: dict[str, Row] = {}
    drawn: dict[tuple[str, str], int] = {}
    for row_id, meta in key["rows"].items():
        band = band_of(meta["stratum"])
        if meta["strength"] != band:
            raise ValueError(f"{row_id}: strength {meta['strength']!r} contradicts stratum")
        cell = (meta["chain"], meta["stratum"])
        if cell not in population:
            raise ValueError(f"{row_id}: stratum {cell} has no population entry")
        rows[row_id] = Row(row_id, meta["chain"], meta["stratum"], band)
        drawn[cell] = drawn.get(cell, 0) + 1
    for cell, count in drawn.items():
        if count > population[cell]:
            raise ValueError(f"stratum {cell}: {count} sampled rows exceed population")
    if len(rows) != key["sample_size"]:
        raise ValueError("answer key: number of rows differs from sample_size")
    return Design(rows=rows, population=population)


def load_sheet(path: Path, row_ids: set[str]) -> dict[str, dict[str, str]]:
    """Load one rating sheet. Returns ``row_id -> {field: value}`` for the three judged fields.

    Raises ``ValueError`` on a wrong header, on a row set that differs from ``row_ids`` in any way,
    and on any answer outside the protocol vocabulary (no normalisation is applied).
    """
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != SHEET_HEADER:
            raise ValueError(f"{path.name}: unexpected header {reader.fieldnames}")
        out: dict[str, dict[str, str]] = {}
        for record in reader:
            row_id = record["row_id"]
            if row_id in out:
                raise ValueError(f"{path.name}: duplicated row {row_id}")
            answers = {}
            for field, allowed in VOCABULARY.items():
                value = record[field]
                if value not in allowed:
                    raise ValueError(f"{path.name}: {row_id} {field}={value!r} not in vocabulary")
                answers[field] = value
            out[row_id] = answers
    if set(out) != row_ids:
        missing, extra = sorted(row_ids - set(out)), sorted(set(out) - row_ids)
        raise ValueError(f"{path.name}: {len(missing)} rows missing, {len(extra)} extra")
    return out


def sheet_path(rater: str, release_root: Path = RELEASE_ROOT) -> Path:
    """Path of a released rating sheet by its released rater identifier."""
    return release_root / SHEET_DIR / SHEET_TEMPLATE.format(rater=rater)


def conjunction(answers: dict[str, str]) -> bool | None:
    """The registered derived label: destination AND call to action.

    ``True`` when both are ``yes``; ``False`` when either is ``no``; ``None`` (unresolved)
    otherwise, which is the case of one ``yes`` and one ``unclear``, or two ``unclear``.
    """
    destination, call = answers["destination"], answers["call_to_action"]
    if destination == "yes" and call == "yes":
        return True
    if destination == "no" or call == "no":
        return False
    return None


def agreed(first: bool | None, second: bool | None) -> bool | None:
    """Agreed-set label of the primary pair: their common resolved value, else ``None``."""
    if first is None or second is None or first != second:
        return None
    return first


def adjudicated(first: bool | None, second: bool | None, third: bool | None) -> bool | None:
    """Adjudicated label: the primary pair's agreed value, otherwise the adjudicator's value.

    The adjudicator rated every row without seeing the pair's answers, so this is a tie-break and
    not a reconciliation. ``None`` when the pair do not agree and the adjudicator is unresolved.
    """
    pair = agreed(first, second)
    return pair if pair is not None else third


def tier_roles(release_root: Path = RELEASE_ROOT) -> dict[str, object]:
    """Released rater roles: ``{"pair": (id, id), "adjudicator": id, "author_raters": (...)}``."""
    tier = json.loads((release_root / TIER).read_text(encoding="utf-8"))
    pair = tuple(r["id"] for r in tier["raters"])
    if len(pair) != 2:
        raise ValueError("tier record does not name exactly two primary raters")
    return {
        "pair": pair,
        "adjudicator": tier["adjudicator"]["id"],
        "author_raters": tuple(r["id"] for r in tier.get("additional_raters", []) if r["author"]),
    }
