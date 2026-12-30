"""Case-level NetworkX Evidence Graph builder formatted for React Flow."""

import uuid

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import repeatable_read_only_session
from app.models.intelligence import IntelEntity, IntelEntityRelationship


def build_evidence_graph(
    db: Session,
    case_id: uuid.UUID,
    *,
    entity_type: str | None = None,
    relationship_type: str | None = None,
) -> dict:
    """Build graph from one read-only PostgreSQL snapshot."""
    with repeatable_read_only_session() as snapshot_db:
        return _build_evidence_graph_snapshot(
            snapshot_db,
            case_id,
            entity_type=entity_type,
            relationship_type=relationship_type,
        )


def _build_evidence_graph_snapshot(
    db: Session,
    case_id: uuid.UUID,
    *,
    entity_type: str | None = None,
    relationship_type: str | None = None,
) -> dict:
    """Build a traceable NetworkX graph and export React Flow nodes and edges."""
    entities = (
        db.execute(select(IntelEntity).where(IntelEntity.case_id == case_id))
        .scalars()
        .all()
    )
    rels = (
        db.execute(select(IntelEntityRelationship).where(IntelEntityRelationship.case_id == case_id))
        .scalars()
        .all()
    )

    g = nx.MultiDiGraph()
    entity_map = {e.id: e for e in entities}

    for e in entities:
        if entity_type and e.entity_type != entity_type:
            continue
        g.add_node(
            str(e.id),
            entity_type=e.entity_type,
            label=e.display_name,
            canonical_value=e.canonical_value,
            confidence=e.confidence_category,
            source_event_ids=e.source_event_ids,
        )

    edges_out: list[dict] = []
    for r in rels:
        if relationship_type and r.relationship_type != relationship_type:
            continue
        src_str, dst_str = str(r.source_entity_id), str(r.target_entity_id)
        if src_str not in g.nodes or dst_str not in g.nodes:
            continue
        g.add_edge(src_str, dst_str, key=str(r.id), relationship_type=r.relationship_type)
        edges_out.append(
            {
                "id": str(r.id),
                "source": src_str,
                "target": dst_str,
                "relationship_type": r.relationship_type,
                "confidence_category": r.confidence_category,
                "is_inferred": r.is_inferred,
                "review_status": r.review_status,
                "explanation": r.explanation,
                "limitations": r.limitations,
                "source_event_ids": r.source_event_ids,
                "source_evidence_ids": r.source_evidence_ids,
            }
        )

    # Deterministic grid/circular layout coordinates using NetworkX
    pos = nx.spring_layout(g, seed=42, scale=320) if len(g.nodes) > 0 else {}
    nodes_out: list[dict] = []
    for node_id, attrs in g.nodes(data=True):
        xy = pos.get(node_id, (0.0, 0.0))
        nodes_out.append(
            {
                "id": node_id,
                "entity_type": attrs["entity_type"],
                "label": attrs["label"],
                "canonical_value": attrs["canonical_value"],
                "confidence_category": attrs["confidence"],
                "source_event_ids": attrs["source_event_ids"],
                "position": {"x": round(float(xy[0]) + 400, 1), "y": round(float(xy[1]) + 300, 1)},
            }
        )

    return {
        "case_id": str(case_id),
        "node_count": len(nodes_out),
        "edge_count": len(edges_out),
        "nodes": nodes_out,
        "edges": edges_out,
    }
