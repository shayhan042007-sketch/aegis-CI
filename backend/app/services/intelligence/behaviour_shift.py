"""Deterministic, explainable temporal behaviour-shift suggestions (M3).

This module describes observed changes in supplied records. It does not infer
intent or wrongdoing, and never writes to case data.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

MODEL_VERSION = "aegis-behaviour-shift-rules-v1"


@dataclass(frozen=True)
class BehaviourEvent:
    event_id: str
    evidence_id: str
    timestamp: datetime | None
    actor_key: str
    activity: str
    sequence_key: str = ""
    timestamp_uncertain: bool = False


def _hour(event: BehaviourEvent) -> int:
    value = event.timestamp
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).hour


def analyze_behaviour(events: Iterable[BehaviourEvent], *, minimum_baseline: int = 3) -> dict:
    rows = list(events)
    grouped: dict[str, list[BehaviourEvent]] = defaultdict(list)
    for row in rows:
        grouped[row.actor_key].append(row)
    suggestions = []
    for actor, actor_rows in sorted(grouped.items()):
        timed = sorted((r for r in actor_rows if r.timestamp is not None), key=lambda r: (r.timestamp, r.event_id))
        missing = [r for r in actor_rows if r.timestamp is None]
        # Compare the first and second halves, requiring enough observations in
        # each half. This remains stable and intentionally conservative.
        midpoint = len(timed) // 2
        baseline, recent = timed[:midpoint], timed[midpoint:]
        indicators = []
        severity = "LOW"
        if len(baseline) >= minimum_baseline and len(recent) >= minimum_baseline:
            old_duration = max((baseline[-1].timestamp - baseline[0].timestamp).total_seconds(), 1.0)
            new_duration = max((recent[-1].timestamp - recent[0].timestamp).total_seconds(), 1.0)
            old_rate = len(baseline) / old_duration
            new_rate = len(recent) / new_duration
            ratio = new_rate / max(old_rate, 1e-12)
            if ratio >= 2.0 or ratio <= 0.5:
                indicators.append({"kind": "FREQUENCY_SHIFT", "baseline_count": len(baseline),
                    "recent_count": len(recent), "ratio": round(ratio, 3),
                    "explanation": "Observed event rates per unit time differ between chronological periods."})
                severity = "MODERATE"
            old_hours, new_hours = Counter(map(_hour, baseline)), Counter(map(_hour, recent))
            old_hour, new_hour = old_hours.most_common(1)[0][0], new_hours.most_common(1)[0][0]
            if old_hour != new_hour and max(old_hours.values()) >= 2 and max(new_hours.values()) >= 2:
                indicators.append({"kind": "TIMING_SHIFT", "baseline_peak_utc_hour": old_hour,
                    "recent_peak_utc_hour": new_hour,
                    "explanation": "The most common UTC hour changed between observed periods."})
                severity = "MODERATE"
            old_activities = Counter(r.activity for r in baseline)
            new_activities = Counter(r.activity for r in recent)
            novel = sorted(set(new_activities) - set(old_activities))
            if novel:
                indicators.append({"kind": "NOVEL_ACTIVITY", "activities": novel,
                    "explanation": "Activity categories appear in the recent period but not in the available baseline."})
                severity = "MODERATE"
            old_sequence = [r.sequence_key for r in baseline if r.sequence_key]
            new_sequence = [r.sequence_key for r in recent if r.sequence_key]
            if len(old_sequence) >= 2 and len(new_sequence) >= 2:
                old_pairs = set(zip(old_sequence, old_sequence[1:]))
                new_pairs = set(zip(new_sequence, new_sequence[1:]))
                unusual = sorted({f"{a}->{b}" for a, b in new_pairs - old_pairs})
                if unusual:
                    indicators.append({"kind": "SEQUENCE_CHANGE", "new_transitions": unusual[:10],
                        "explanation": "Recent ordered activity includes transitions absent from baseline."})
        if indicators:
            suggestions.append({"subject_ref": actor, "severity": severity,
                "baseline": {"start": baseline[0].timestamp.isoformat(), "end": baseline[-1].timestamp.isoformat(), "observations": len(baseline)} if baseline else None,
                "recent": {"start": recent[0].timestamp.isoformat(), "end": recent[-1].timestamp.isoformat(), "observations": len(recent)} if recent else None,
                "indicators": indicators,
                "timestamps": [r.timestamp.isoformat() for r in recent],
                "source_event_ids": [r.event_id for r in actor_rows],
                "source_evidence_ids": sorted({r.evidence_id for r in actor_rows}),
                "limitations": ["Observed records may be incomplete; absence from this case is not proof of absence.", "Behavioural shifts are review prompts and do not establish criminal activity."] + ([f"{len(missing)} observation(s) have no usable timestamp and were excluded from temporal comparisons."] if missing else [])})
    return {"model_version": MODEL_VERSION, "observations": len(rows), "timed_observations": sum(r.timestamp is not None for r in rows),
        "untimed_observations": sum(r.timestamp is None for r in rows), "suggestions": suggestions}
