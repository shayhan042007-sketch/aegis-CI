"""Build an investigator-independent graph for local flow-model experiments.

Ground-truth labels are deliberately not accepted by this module. The graph is
constructed only from normalized evidence and derived intelligence rows.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import IntelEntity, IntelEntityIdentifier, IntelEntityRelationship
from app.models.parsing import NormalizedEvent


@dataclass(frozen=True)
class FlowNode:
    node_id: str
    node_kind: str
    entity_type: str | None = None
    record_type: str | None = None
    confidence_category: str | None = None
    amount: float | None = None
    currency: str | None = None
    timestamp: Any | None = None
    timestamp_uncertain: bool = False
    primary_present: bool = False
    secondary_present: bool = False
    source_port_present: bool = False
    latitude: float | None = None
    longitude: float | None = None
    source_event_ids: tuple[str, ...] = ()
    source_evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class FlowEdge:
    source: str
    target: str
    edge_type: str
    confidence_category: str | None = None
    is_inferred: bool = False
    review_status: str | None = None
    source_event_ids: tuple[str, ...] = ()
    source_evidence_ids: tuple[str, ...] = ()


@dataclass
class FlowGraph:
    case_id: str
    nodes: dict[str, FlowNode] = field(default_factory=dict)
    edges: list[FlowEdge] = field(default_factory=list)


def _strings(values: Any) -> tuple[str, ...]:
    if not values:
        return ()
    return tuple(sorted({str(value) for value in values if value is not None}))


def _number(value: Any) -> float | None:
    if value is None:
        return None
    return float(value if isinstance(value, Decimal) else value)


def build_flow_graph(db: Session, case_id: uuid.UUID) -> FlowGraph:
    """Build entity, normalized-event, and provenance edges for one case."""
    entities = db.execute(select(IntelEntity).where(IntelEntity.case_id == case_id)).scalars().all()
    events = db.execute(select(NormalizedEvent).where(NormalizedEvent.case_id == case_id)).scalars().all()
    relationships = (
        db.execute(
            select(IntelEntityRelationship).where(IntelEntityRelationship.case_id == case_id)
        )
        .scalars()
        .all()
    )
    identifiers = (
        db.execute(select(IntelEntityIdentifier).where(IntelEntityIdentifier.case_id == case_id))
        .scalars()
        .all()
    )
    entities.sort(key=lambda row: str(row.id))
    events.sort(key=lambda row: str(row.id))
    relationships.sort(key=lambda row: str(row.id))
    identifiers.sort(key=lambda row: (str(row.entity_id), str(row.source_event_id), str(row.id)))

    graph = FlowGraph(case_id=str(case_id))
    evidence_by_entity: dict[uuid.UUID, set[str]] = {}
    for identifier in identifiers:
        evidence_by_entity.setdefault(identifier.entity_id, set()).add(str(identifier.source_evidence_id))
    for relationship in relationships:
        for entity_id in (relationship.source_entity_id, relationship.target_entity_id):
            evidence_by_entity.setdefault(entity_id, set()).update(_strings(relationship.source_evidence_ids))
    for entity in entities:
        graph.nodes[f"entity:{entity.id}"] = FlowNode(
            node_id=f"entity:{entity.id}",
            node_kind="ENTITY",
            entity_type=entity.entity_type,
            confidence_category=entity.confidence_category,
            source_event_ids=_strings(entity.source_event_ids),
            source_evidence_ids=tuple(sorted(evidence_by_entity.get(entity.id, set()))),
        )
    event_by_id = {event.id: event for event in events}
    for event in events:
        node_id = f"event:{event.id}"
        graph.nodes[node_id] = FlowNode(
            node_id=node_id,
            node_kind="EVENT",
            record_type=event.record_type,
            amount=_number(event.amount_decimal),
            currency=event.currency,
            timestamp=event.normalized_timestamp_utc,
            timestamp_uncertain=event.timestamp_uncertain,
            primary_present=bool(event.primary_identifier_norm),
            secondary_present=bool(event.secondary_identifier_norm),
            source_port_present=event.source_port is not None,
            latitude=_number(event.latitude),
            longitude=_number(event.longitude),
            source_event_ids=(str(event.id),),
            source_evidence_ids=(str(event.evidence_id),),
        )

    # Identifier rows provide explicit evidence-backed entity/event links.
    for identifier in identifiers:
        event = event_by_id.get(identifier.source_event_id)
        if event is None or identifier.entity_id not in {entity.id for entity in entities}:
            continue
        source_evidence_ids = (str(identifier.source_evidence_id),)
        graph.edges.append(
            FlowEdge(
                source=f"entity:{identifier.entity_id}",
                target=f"event:{identifier.source_event_id}",
                edge_type=f"OBSERVED_{identifier.identifier_type}",
                source_event_ids=(str(identifier.source_event_id),),
                source_evidence_ids=source_evidence_ids,
            )
        )
    entity_ids = {entity.id for entity in entities}
    for relationship in relationships:
        if relationship.source_entity_id not in entity_ids or relationship.target_entity_id not in entity_ids:
            continue
        graph.edges.append(
            FlowEdge(
                source=f"entity:{relationship.source_entity_id}",
                target=f"entity:{relationship.target_entity_id}",
                edge_type=relationship.relationship_type,
                confidence_category=relationship.confidence_category,
                is_inferred=relationship.is_inferred,
                review_status=relationship.review_status,
                source_event_ids=_strings(relationship.source_event_ids),
                source_evidence_ids=_strings(relationship.source_evidence_ids),
            )
        )

    graph.edges.sort(key=lambda edge: (edge.source, edge.target, edge.edge_type, edge.source_event_ids))
    return graph
