"""The rating instrument: what a model rater is shown and how its answer is read.

Purpose
-------
A model must rate a contract under the same written instructions as the human raters. This module
builds the two messages of a request and validates the answer.

Design choices, each of which is part of the instrument and is hashed into every run record:

* The released rater instructions are included whole and unchanged. A short preface says that the
  parts about the web page, the spreadsheet and the translator describe how human answers are
  collected. A short closing paragraph fixes the answer format. Nothing else is added, so the
  wording of the task is not a choice made for this study.
* The two strings of a contract are shown as JSON string literals. They are written by third
  parties and may hold line breaks, quotes and invisible characters; a JSON literal shows every
  character and cannot be mistaken for part of the instructions. Characters outside ASCII are
  left as they are, because the instructions ask the rater to read lookalike characters.
* An answer is accepted only if it is a JSON object with exactly the five keys of the rating
  sheet and values from the instructions' vocabulary. Nothing is repaired: no case folding, no
  trimming, no default. An answer that fails is recorded as invalid with the reason.

Inputs:  the released instructions file; a contract's name and symbol.
Outputs: message strings, a JSON schema for constrained output, and :class:`Parsed` answers.
Side effects: none.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .release import RELEASE_ROOT, VOCABULARY

INSTRUMENT_VERSION = "draft-1"  # changed with any edit of the texts below, until the freeze
PROTOCOL_FILE = Path("papers") / "lure-broadcast" / "docs" / "ANNOTATION_PROTOCOL_V2.md"
BEGIN_MARK = "===== BEGIN INSTRUCTIONS GIVEN TO EVERY RATER ====="
END_MARK = "===== END INSTRUCTIONS GIVEN TO EVERY RATER ====="

PREFACE = (
    "You are taking part in a measurement study as one of several independent raters. Below are "
    "the written instructions that every rater received, unchanged. You will be shown one row at a "
    "time. Where the instructions describe a web page, a spreadsheet, a translator or how to hand "
    "in the work, they describe how answers are collected from human raters; you only give the "
    "answers for the row you are shown."
)
ANSWER_FORMAT = (
    "Give your answer for the row as one JSON object with exactly these keys: \"destination\", "
    "\"call_to_action\", \"cta_language\", \"purpose\", \"notes\". Use only the values listed in "
    "the instructions. Use an empty string for \"cta_language\" when \"call_to_action\" is not "
    "\"yes\", and an empty string for \"notes\" when you have nothing to note."
)
ROW_TEMPLATE = (
    "Row to label.\n"
    "name: {name}\n"
    "symbol: {symbol}\n\n"
    "The two texts are shown as JSON strings so that every character is visible. Judge the texts "
    "themselves."
)
FREE_TEXT_FIELDS = ("cta_language", "notes")
ANSWER_KEYS = ("destination", "call_to_action", "cta_language", "purpose", "notes")


@dataclass(frozen=True)
class Parsed:
    """A validated answer, or the reason why the reply is not one."""

    valid: bool
    answers: "dict[str, str] | None"
    reason: str


def protocol_text(release_root: Path = RELEASE_ROOT) -> str:
    """The released rater instructions, exactly as stored (UTF-8)."""
    return (release_root / PROTOCOL_FILE).read_bytes().decode("utf-8")


def system_message(protocol: str) -> str:
    """Preface, the unchanged instructions between two marker lines, and the answer format."""
    if BEGIN_MARK in protocol or END_MARK in protocol:
        raise ValueError("the instructions contain a marker line of this module")
    return f"{PREFACE}\n\n{BEGIN_MARK}\n{protocol}\n{END_MARK}\n\n{ANSWER_FORMAT}"


def quoted(text: str) -> str:
    """A JSON string literal of ``text`` that keeps characters outside ASCII readable."""
    if not isinstance(text, str):
        raise TypeError("name and symbol must be strings")
    return json.dumps(text, ensure_ascii=False)


def user_message(name: str, symbol: str) -> str:
    """The request for one contract. Carries the two strings and nothing else about the contract."""
    return ROW_TEMPLATE.format(name=quoted(name), symbol=quoted(symbol))


def answer_schema() -> dict:
    """JSON schema of an answer, for backends that can constrain their output."""
    properties: dict[str, dict] = {}
    for key in ANSWER_KEYS:
        if key in VOCABULARY:
            properties[key] = {"type": "string", "enum": list(VOCABULARY[key])}
        else:
            properties[key] = {"type": "string"}
    return {"type": "object", "properties": properties, "required": list(ANSWER_KEYS),
            "additionalProperties": False}


def parse_answer(reply: str) -> Parsed:
    """Validate a reply. Never repairs: any departure from the format makes the answer invalid."""
    try:
        value = json.loads(reply)
    except (TypeError, ValueError) as error:
        return Parsed(False, None, f"not JSON: {type(error).__name__}")
    if not isinstance(value, dict):
        return Parsed(False, None, "not a JSON object")
    if set(value) != set(ANSWER_KEYS):
        missing = sorted(set(ANSWER_KEYS) - set(value))
        extra = sorted(set(value) - set(ANSWER_KEYS))
        return Parsed(False, None, f"keys differ: missing {missing}, extra {extra}")
    for key in ANSWER_KEYS:
        if not isinstance(value[key], str):
            return Parsed(False, None, f"{key} is not a string")
    for key, allowed in VOCABULARY.items():
        if value[key] not in allowed:
            return Parsed(False, None, f"{key} outside the vocabulary")
    return Parsed(True, {key: value[key] for key in ANSWER_KEYS}, "")


def instrument_digest(protocol: str) -> str:
    """SHA-256 over everything a model is told apart from the row: system message, row template, schema."""
    material = json.dumps({"system": system_message(protocol), "row_template": ROW_TEMPLATE,
                           "schema": answer_schema(), "version": INSTRUMENT_VERSION},
                          sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(material.encode("ascii")).hexdigest()
