"""Read-only Tamil-script and transliterated-name candidate matching.

Scores are deterministic review-priority values, not identity probabilities.
This module never changes entities or relationships.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import IntelEntity, IntelEntityIdentifier

MATCHER_VERSION = "aegis-tamil-name-twin-v1"
MAX_NAME_RECORDS = 600
MAX_ENTITIES = 250
DEFAULT_TOP_K = 30
MAX_TOP_K = 50
DEFAULT_MINIMUM_SCORE = 42.0

_INDEPENDENT_VOWELS = {
    "அ": "a", "ஆ": "aa", "இ": "i", "ஈ": "ii", "உ": "u", "ஊ": "uu",
    "எ": "e", "ஏ": "ee", "ஐ": "ai", "ஒ": "o", "ஓ": "oo", "ஔ": "au",
}
_VOWEL_SIGNS = {
    "ா": "aa", "ி": "i", "ீ": "ii", "ு": "u", "ூ": "uu", "ெ": "e",
    "ே": "ee", "ை": "ai", "ொ": "o", "ோ": "oo", "ௌ": "au",
}
_CONSONANTS = {
    "க": "k", "ங": "ng", "ச": "c", "ஜ": "j", "ஞ": "nj", "ட": "t",
    "ண": "n", "த": "th", "ந": "n", "ன": "n", "ப": "p", "ம": "m",
    "ய": "y", "ர": "r", "ற": "r", "ல": "l", "ள": "l", "ழ": "zh",
    "வ": "v", "ஷ": "sh", "ஸ": "s", "ஹ": "h", "க்ஷ": "ksh",
}


def normalize_name(value: str) -> str:
    """NFKC, case-fold and turn punctuation/spacing into stable token boundaries."""
    value = unicodedata.normalize("NFKC", value).casefold()
    chars = [char if char.isspace() or unicodedata.category(char)[0] in {"L", "N", "M"} else " " for char in value]
    return " ".join("".join(chars).split())


def transliterate_tamil(value: str) -> str:
    """Apply a documented, deterministic Tamil-to-Latin transliteration approximation."""
    text = unicodedata.normalize("NFKC", value).casefold()
    output: list[str] = []
    index = 0
    while index < len(text):
        # Grantha conjunct used in some names.
        if text.startswith("க்ஷ", index):
            output.append("ksha")
            index += 3
            continue
        char = text[index]
        if char in _INDEPENDENT_VOWELS:
            output.append(_INDEPENDENT_VOWELS[char])
        elif char in _CONSONANTS:
            base = _CONSONANTS[char]
            next_char = text[index + 1] if index + 1 < len(text) else ""
            if next_char == "்":
                output.append(base)
                index += 1
            elif next_char in _VOWEL_SIGNS:
                output.append(base + _VOWEL_SIGNS[next_char])
                index += 1
            else:
                output.append(base + "a")
        elif char in _VOWEL_SIGNS or char == "்":
            # A detached sign/pulli is not independently pronounced.
            pass
        else:
            output.append(char)
        index += 1
    return "".join(output)


def _roman_key(value: str) -> str:
    """Fold common Latin transliteration choices to a compact comparison form."""
    key = normalize_name(transliterate_tamil(value))
    key = key.replace(" ", "")
    for pattern, replacement in (
        ("aa", "a"), ("ii", "i"), ("ee", "i"), ("uu", "u"), ("oo", "u"),
        ("ai", "ai"), ("au", "au"), ("zh", "l"), ("th", "t"), ("dh", "t"),
        ("sh", "s"), ("ch", "c"), ("ph", "p"), ("bh", "b"), ("gh", "k"),
        ("w", "v"),
    ):
        key = key.replace(pattern, replacement)
    key = re.sub(r"(.)\1+", r"\1", key)
    return key


def _phonetic_key(value: str) -> str:
    key = _roman_key(value)
    # Preserve first vowel, collapse later vowels, then simplify common consonant pairs.
    key = re.sub(r"(?<=[a-z])[aeiou]", "", key)
    key = re.sub(r"[cqs]", "k", key)
    key = re.sub(r"[dt]", "t", key)
    key = re.sub(r"[bp]", "p", key)
    return key


def score_name_pair(left: str, right: str) -> dict:
    """Return explainable similarity signals and a non-probabilistic review score."""
    left_normalized, right_normalized = normalize_name(left), normalize_name(right)
    left_roman, right_roman = _roman_key(left), _roman_key(right)
    left_phonetic, right_phonetic = _phonetic_key(left), _phonetic_key(right)
    char_similarity = fuzz.ratio(left_roman, right_roman) if left_roman and right_roman else 0.0
    token_similarity = fuzz.token_set_ratio(left_roman, right_roman) if left_roman and right_roman else 0.0
    phonetic_similarity = fuzz.ratio(left_phonetic, right_phonetic) if left_phonetic and right_phonetic else 0.0
    score = round(0.35 * char_similarity + 0.35 * token_similarity + 0.30 * phonetic_similarity, 2)
    if score >= 85:
        category = "STRONG_CANDIDATE"
    elif score >= 65:
        category = "POSSIBLE_CANDIDATE"
    else:
        category = "WEAK_CANDIDATE"
    reasons = [
        f"Character similarity after transliteration normalization: {char_similarity:.1f}%.",
        f"Token similarity after transliteration normalization: {token_similarity:.1f}%.",
        f"Approximate phonetic-key similarity: {phonetic_similarity:.1f}%.",
    ]
    if left_normalized != right_normalized and left_roman == right_roman:
        reasons.append("Different source scripts or spelling forms converge to the same normalized transliteration key.")
    elif left_normalized == right_normalized:
        reasons.append("Normalized source names are identical.")
    return {
        "score": score,
        "category": category,
        "left_normalized": left_normalized,
        "right_normalized": right_normalized,
        "left_transliteration": left_roman,
        "right_transliteration": right_roman,
        "character_similarity": round(char_similarity, 2),
        "token_similarity": round(token_similarity, 2),
        "phonetic_similarity": round(phonetic_similarity, 2),
        "matching_reasons": reasons,
    }


@dataclass(frozen=True)
class _NameSource:
    entity_id: uuid.UUID
    display_name: str
    original_name: str
    event_id: str | None
    evidence_id: str | None


def find_tamil_name_twins(
    db: Session,
    case_id: uuid.UUID,
    *,
    top_k: int = DEFAULT_TOP_K,
    minimum_score: float = DEFAULT_MINIMUM_SCORE,
) -> dict:
    """Rank name-only candidate pairs from case-scoped subscriber-name identifiers."""
    rows = db.execute(
        select(IntelEntity, IntelEntityIdentifier)
        .join(IntelEntityIdentifier, IntelEntityIdentifier.entity_id == IntelEntity.id)
        .where(
            IntelEntity.case_id == case_id,
            IntelEntityIdentifier.case_id == case_id,
            IntelEntity.entity_type == "PERSON_CANDIDATE",
            IntelEntityIdentifier.identifier_type == "SUBSCRIBER_NAME",
        )
        .order_by(IntelEntity.id, IntelEntityIdentifier.id)
        .limit(MAX_NAME_RECORDS + 1)
    ).all()
    truncated = len(rows) > MAX_NAME_RECORDS
    rows = rows[:MAX_NAME_RECORDS]
    by_entity: dict[uuid.UUID, list[_NameSource]] = {}
    for entity, identifier in rows:
        original = (identifier.raw_value or entity.display_name or "").strip()
        if not original:
            continue
        by_entity.setdefault(entity.id, []).append(
            _NameSource(
                entity_id=entity.id,
                display_name=entity.display_name,
                original_name=original,
                event_id=str(identifier.source_event_id) if identifier.source_event_id else None,
                evidence_id=str(identifier.source_evidence_id) if identifier.source_evidence_id else None,
            )
        )

    entity_ids = sorted(by_entity, key=str)
    if len(entity_ids) > MAX_ENTITIES:
        entity_ids = entity_ids[:MAX_ENTITIES]
        truncated = True

    candidate_count = 0
    candidates: list[dict] = []
    for index, left_id in enumerate(entity_ids):
        for right_id in entity_ids[index + 1 :]:
            best: tuple[float, _NameSource, _NameSource, dict] | None = None
            for left_source in by_entity[left_id]:
                for right_source in by_entity[right_id]:
                    compared = score_name_pair(left_source.original_name, right_source.original_name)
                    row = (compared["score"], left_source, right_source, compared)
                    if best is None or (row[0], row[1].original_name, row[2].original_name) > (
                        best[0], best[1].original_name, best[2].original_name
                    ):
                        best = row
            if best is None or best[0] < minimum_score:
                continue
            candidate_count += 1
            _, left_source, right_source, compared = best
            candidates.append(
                {
                    "source_entity_id": str(left_id),
                    "target_entity_id": str(right_id),
                    "source_display_name": left_source.display_name,
                    "target_display_name": right_source.display_name,
                    "source_original_name": left_source.original_name,
                    "target_original_name": right_source.original_name,
                    **compared,
                    "source_event_ids": sorted({value for value in (left_source.event_id, right_source.event_id) if value}),
                    "source_evidence_ids": sorted({value for value in (left_source.evidence_id, right_source.evidence_id) if value}),
                    "label": "UNVERIFIED IDENTITY CANDIDATE",
                }
            )
    candidates.sort(key=lambda item: (-item["score"], item["source_entity_id"], item["target_entity_id"]))
    return {
        "case_id": str(case_id),
        "available": True,
        "matcher_version": MATCHER_VERSION,
        "top_k": top_k,
        "minimum_score": minimum_score,
        "names_examined": len(rows),
        "entities_examined": len(entity_ids),
        "candidate_count": candidate_count,
        "candidate_set_truncated": truncated,
        "candidates": candidates[:top_k],
        "message": None if candidates else "No subscriber-name candidate pairs met the selected minimum score.",
    }
