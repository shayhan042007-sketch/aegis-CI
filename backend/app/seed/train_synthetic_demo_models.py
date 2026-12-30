"""Train reproducible local demo artifacts from synthetic, label-isolated cases.

Artifacts are written to the configured runtime model directories and should not
be committed. The synthetic training/evaluation data does not establish
real-world model accuracy.
"""

from __future__ import annotations

import os
from pathlib import Path

from app.seed.operation_nila import generate_synthetic_flow_cases
from app.services.intelligence.flow_training import train_flow_model
from app.services.intelligence.lead_ranking_dataset import build_lead_ranking_dataset
from app.services.intelligence.lead_ranking_model import train_lead_ranker


def main() -> None:
    backend_root = Path(__file__).resolve().parents[2]
    model_root = backend_root.parent / "storage" / "models"
    flow_dir = Path(os.getenv("FLOW_SAGE_ARTIFACT_DIR") or model_root / "flow_sage")
    ranker_dir = Path(os.getenv("LEAD_RANKER_ARTIFACT_DIR") or model_root / "lead_ranker")
    cases = generate_synthetic_flow_cases(seed=2026)

    flow_result = train_flow_model(cases, flow_dir, seed=2026)
    dataset = build_lead_ranking_dataset(cases, seed=2026)
    ranker_result = train_lead_ranker(dataset, ranker_dir, seed=2026)

    print(f"Synthetic FlowSAGE demo artifact: {flow_dir}")
    print(f"FlowSAGE version: {flow_result.metadata['model_version']}")
    print(f"Synthetic lead-ranker demo artifact: {ranker_dir}")
    print(f"Lead ranker version: {ranker_result.metadata['model_version']}")
    print("These synthetic artifacts support workflow demonstration only; they do not establish real-world accuracy.")


if __name__ == "__main__":
    main()
