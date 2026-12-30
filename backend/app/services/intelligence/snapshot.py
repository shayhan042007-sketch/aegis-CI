"""Coherent serialization of current intelligence result tables."""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session


_TABLES = {
    "entities": "intel_entities",
    "identifiers": "intel_entity_identifiers",
    "identity_windows": "intel_identity_windows",
    "relationships": "intel_entity_relationships",
    "correlations": "intel_correlations",
    "patterns": "intel_patterns",
    "guidance": "intel_guidance_items",
}


def snapshot_case_results(db: Session, case_id: uuid.UUID) -> dict[str, list[dict]]:
    """Return all result tables from one PostgreSQL statement snapshot."""
    select_parts = [
        f"COALESCE((SELECT jsonb_agg(to_jsonb(t) ORDER BY t.id) "
        f"FROM {table_name} AS t WHERE t.case_id = :case_id), '[]'::jsonb) AS {key}"
        for key, table_name in _TABLES.items()
    ]
    row = db.execute(text("SELECT " + ", ".join(select_parts)), {"case_id": case_id}).mappings().one()
    return {key: row[key] for key in _TABLES}
