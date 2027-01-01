"""Professional multi-page PDF renderer using ReportLab."""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.models.report import ReportType

NAVY = colors.HexColor("#0f172a")
SLATE = colors.HexColor("#334155")
LIGHT_BG = colors.HexColor("#f1f5f9")
ACCENT = colors.HexColor("#0284c7")


def _build_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "AegisTitle",
            parent=base["Title"],
            fontSize=20,
            leading=24,
            textColor=NAVY,
            spaceAfter=8,
        ),
        "h1": ParagraphStyle(
            "AegisH1",
            parent=base["Heading1"],
            fontSize=13,
            leading=17,
            textColor=ACCENT,
            spaceBefore=12,
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "AegisH2",
            parent=base["Heading2"],
            fontSize=10.5,
            leading=14,
            textColor=NAVY,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "AegisBody",
            parent=base["BodyText"],
            fontSize=9,
            leading=12.5,
            textColor=SLATE,
            spaceAfter=4,
        ),
        "cell": ParagraphStyle(
            "AegisCell",
            parent=base["BodyText"],
            fontSize=7.8,
            leading=10,
            textColor=SLATE,
        ),
    }


def _styled_table(data: list[list], col_widths: list[float]) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tbl


def _p(text: object, style: ParagraphStyle) -> Paragraph:
    safe = (
        str(text or "—")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return Paragraph(safe, style)


def render_report_pdf(
    dest_path: Path,
    *,
    report_type: ReportType,
    report_reference: str,
    version_number: int,
    snapshot: dict,
) -> None:
    """Render a polished multi-page PDF report with headers, footers, page numbers, and tables."""
    styles = _build_styles()
    case = snapshot["case"]
    prep = snapshot["prepared_by"]

    def _draw_chrome(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(
            18 * mm,
            286 * mm,
            f"AEGIS-CI | {case['case_number']} | {report_reference} (v{version_number})",
        )
        canvas.drawRightString(192 * mm, 286 * mm, snapshot["confidentiality"])
        canvas.drawString(
            18 * mm,
            10 * mm,
            f"Prepared by: {prep['full_name']} | Generated: {snapshot['generated_at_utc'][:19]} UTC",
        )
        canvas.drawRightString(192 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(dest_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"{report_reference} - {report_type.value}",
    )

    story = []
    titles = {
        ReportType.INVESTIGATION_SUMMARY: "Investigation Summary Report",
        ReportType.DIGITAL_EVIDENCE_ANALYSIS: "Digital Evidence Analysis Report",
        ReportType.APCI_INTELLIGENCE: "APCI Intelligence & Proof-Carrying Report",
    }

    # Cover Page
    story.append(Spacer(1, 20 * mm))
    story.append(_p("AEGIS-CI — AUTONOMOUS EVIDENCE GRAPH & INVESTIGATION SYSTEM", styles["h2"]))
    story.append(_p(titles[report_type], styles["title"]))
    story.append(Spacer(1, 6 * mm))
    cover_rows = [
        ["Field", "Value"],
        ["Report Reference", report_reference],
        ["Report Version", f"v{version_number}"],
        ["Case Reference", case["case_number"]],
        ["Origin Complaint", case["origin_complaint_ref"]],
        ["Case Status", case["status"]],
        ["Prepared By", f"{prep['full_name']} ({prep['email']})"],
        ["Generated (UTC)", snapshot["generated_at_utc"]],
        ["Classification", snapshot["confidentiality"]],
    ]
    story.append(
        _styled_table(
            [[_p(c, styles["cell"]) for c in r] for r in cover_rows],
            [50 * mm, 120 * mm],
        )
    )
    story.append(Spacer(1, 8 * mm))
    story.append(
        _p(
            "NOTICE: AEGIS-CI is an investigation support system. It does not determine guilt, "
            "assign suspect probabilities, or execute automated legal or financial actions.",
            styles["body"],
        )
    )
    story.append(PageBreak())

    # Table of Contents & Report Body
    if report_type == ReportType.INVESTIGATION_SUMMARY:
        _append_summary_sections(story, snapshot, styles)
    elif report_type == ReportType.DIGITAL_EVIDENCE_ANALYSIS:
        _append_evidence_sections(story, snapshot, styles)
    else:
        _append_apci_sections(story, snapshot, styles)

    doc.build(story, onFirstPage=_draw_chrome, onLaterPages=_draw_chrome)


def _append_summary_sections(story: list, snap: dict, styles: dict) -> None:
    case = snap["case"]
    story.append(_p("Table of Contents", styles["h1"]))
    for item in [
        "1. Case Overview",
        "2. Investigation Timeline",
        "3. Identified Entities",
        "4. Investigation Findings & APCI Claims",
        "5. Evidence Gaps & Uncertainties",
        "6. Current Investigation Status & Next Actions",
    ]:
        story.append(_p(item, styles["body"]))

    story.append(_p("1. Case Overview", styles["h1"]))
    story.append(
        _p(
            f"Case {case['case_number']} ({case['category']}, District: {case['district']}) "
            f"originated from complaint {case['origin_complaint_ref']}. "
            f"Assigned IOs: {', '.join(case['assigned_ios']) or 'None'}.",
            styles["body"],
        )
    )
    story.append(_p(f"Description: {case['incident_description']}", styles["body"]))

    story.append(_p("2. Investigation Timeline", styles["h1"]))
    tl_rows = [["Timestamp", "Event", "Details"]]
    for t in snap["timeline"][:25]:
        tl_rows.append([t["timestamp"][:19], t["event"], t["detail"]])
    if len(tl_rows) == 1:
        tl_rows.append(["—", "No timeline events recorded", "—"])
    story.append(
        _styled_table([[_p(c, styles["cell"]) for c in r] for r in tl_rows], [36 * mm, 48 * mm, 86 * mm])
    )

    story.append(_p("3. Identified Entities", styles["h1"]))
    ent_rows = [["Entity Type", "Display Name", "Confidence"]]
    for e in snap["entities"][:40]:
        ent_rows.append([e["type"], e["display_name"], e["confidence"]])
    if len(ent_rows) == 1:
        ent_rows.append(["—", "No resolved entities yet", "—"])
    story.append(
        _styled_table([[_p(c, styles["cell"]) for c in r] for r in ent_rows], [40 * mm, 90 * mm, 40 * mm])
    )

    story.append(_p("4. Investigation Findings & APCI Claims", styles["h1"]))
    for c in snap["claims"]:
        story.append(_p(f"[{c['robustness']}] {c['title']}", styles["h2"]))
        story.append(_p(c["permitted_statement"], styles["body"]))
        story.append(_p(f"Semantic Ceiling: {c['semantic_ceiling']}", styles["body"]))
    if not snap["claims"]:
        story.append(_p("No APCI claims generated yet.", styles["body"]))

    story.append(_p("5. Evidence Gaps & Uncertainties", styles["h1"]))
    for m in snap["coverage_manifests"]:
        story.append(
            _p(
                f"Coverage ({m['classification']}): {m['observed_start']} to {m['observed_end']} | "
                f"Gaps: {len(m['gaps'])}. {m['notes']}",
                styles["body"],
            )
        )
    if not snap["coverage_manifests"]:
        story.append(_p("No coverage manifests recorded.", styles["body"]))

    story.append(_p("6. Current Investigation Status & Next Actions", styles["h1"]))
    for g in snap["guidance"]:
        story.append(_p(f"[{g['priority']} / {g['status']}] {g['title']} — {g['action']}", styles["body"]))


    story.append(_p("7. Evidence Inventory, Review & Integrity", styles["h1"]))
    ev_rows = [["Evidence", "Filename", "Review", "Integrity", "SHA-256"]]
    for ev in snap["evidence"]:
        ev_rows.append([ev["evidence_number"], ev["original_filename"], ev.get("review_status", "PENDING_REVIEW"), ev.get("latest_integrity_result", "NOT_CHECKED"), ev["sha256"][:16] + "..."])
    if len(ev_rows) == 1:
        ev_rows.append(["—", "No evidence registered", "—", "—", "—"])
    story.append(_styled_table([[_p(c, styles["cell"]) for c in row] for row in ev_rows], [31*mm, 55*mm, 27*mm, 29*mm, 28*mm]))
    story.append(_p("A matching SHA-256 shows that current file bytes match the stored digest. It does not prove source authenticity or establish chain of custody.", styles["body"]))

    story.append(_p("8. Pending Evidence Reviews", styles["h1"]))
    if snap.get("pending_evidence_reviews"):
        for ev in snap["pending_evidence_reviews"]:
            story.append(_p(f"{ev['evidence_number']} — {ev['title']} ({ev['original_filename']}); uploaded {ev['uploaded_at']}", styles["body"]))
    else:
        story.append(_p("No evidence reviews are pending.", styles["body"]))

    story.append(_p("9. Investigation Tasks & Outstanding Actions", styles["h1"]))
    task_rows = [["Task", "Assignee", "Priority", "Status", "Due"]]
    for task in snap.get("tasks", []):
        task_rows.append([task["title"], task["assigned_to"], task["priority"], task["status"], task["due_at"] or "Not set"])
    if len(task_rows) == 1:
        task_rows.append(["—", "No tasks recorded", "—", "—", "—"])
    story.append(_styled_table([[_p(c, styles["cell"]) for c in row] for row in task_rows], [55*mm, 36*mm, 21*mm, 27*mm, 31*mm]))
    progress = snap.get("checklist_progress", {})
    story.append(_p(f"Evidence checklist: {progress.get('collected', 0)} collected, {progress.get('pending', 0)} pending, {progress.get('not_applicable', 0)} not applicable. Checklist status does not verify evidence.", styles["body"]))
    for item in snap.get("checklist", []):
        evidence_ref = f" — {item['evidence_number']}" if item.get("evidence_number") else ""
        notes = f" — {item['notes']}" if item.get("notes") else ""
        story.append(_p(f"{item['category']}: {item['status']}{evidence_ref}{notes}", styles["body"]))

    story.append(_p("10. APCI Verification, Assumptions & Intelligence Review", styles["h1"]))
    for claim in snap["claims"]:
        current = [v for v in claim.get("verifications", []) if v.get("version") == claim.get("version")]
        state = "verified for this claim version" if any(v.get("passed") for v in current) else "not currently verified"
        story.append(_p(f"APCI {claim['robustness']} — {claim['title']}: {state}. {claim['permitted_statement']}", styles["body"]))
    if not snap["claims"]:
        story.append(_p("No APCI claims are recorded. Intelligence leads remain advisory and are not proof.", styles["body"]))
    for item in snap.get("handovers", []):
        story.append(_p(f"Handover: {item['sender']} → {item['receiver']}, created {item['created_at']}, acknowledged {item['acknowledged_at'] or 'pending'}.", styles["body"]))


def _append_evidence_sections(story: list, snap: dict, styles: dict) -> None:
    story.append(_p("Table of Contents", styles["h1"]))
    for item in [
        "1. Evidence Register",
        "2. Evidence Processing Summary",
        "3. Normalised Event Sample",
        "4. Cross-Record Correlations",
        "5. Evidence Integrity & Chain of Custody",
        "6. Coverage Analysis",
    ]:
        story.append(_p(item, styles["body"]))

    story.append(_p("1. Evidence Register", styles["h1"]))
    ev_rows = [["Evidence No.", "Category / Type", "Original Filename", "SHA-256 (Prefix)", "Source"]]
    for ev in snap["evidence"]:
        ev_rows.append(
            [
                ev["evidence_number"],
                f"{ev['category']}/{ev['evidence_type']}",
                ev["original_filename"],
                ev["sha256"][:16] + "...",
                ev["source_org"],
            ]
        )
    if len(ev_rows) == 1:
        ev_rows.append(["—", "No evidence registered", "—", "—", "—"])
    story.append(
        _styled_table(
            [[_p(c, styles["cell"]) for c in r] for r in ev_rows],
            [32 * mm, 36 * mm, 38 * mm, 32 * mm, 32 * mm],
        )
    )

    story.append(_p("2. Evidence Processing Summary", styles["h1"]))
    pr_rows = [["Parser", "Format", "Status", "Total", "Valid", "Warn", "Quar", "Dup"]]
    for r in snap["processing_runs"]:
        pr_rows.append(
            [
                r["parser_type"],
                r["format"],
                r["status"],
                r["total_rows"],
                r["valid_rows"],
                r["warning_rows"],
                r["quarantined_rows"],
                r["duplicate_rows"],
            ]
        )
    if len(pr_rows) == 1:
        pr_rows.append(["—", "—", "No runs", 0, 0, 0, 0, 0])
    story.append(
        _styled_table(
            [[_p(c, styles["cell"]) for c in r] for r in pr_rows],
            [22 * mm, 24 * mm, 26 * mm, 18 * mm, 18 * mm, 18 * mm, 22 * mm, 22 * mm],
        )
    )

    story.append(_p("3. Normalised Event Sample", styles["h1"]))
    ev_sample = [["Type", "Row", "Primary", "Secondary", "Timestamp (UTC)", "Amount / IP"]]
    for e in snap["events_sample"][:25]:
        ev_sample.append(
            [e["record_type"], e["row"], e["primary"], e["secondary"], e["timestamp"][:24], e["amount"]]
        )
    if len(ev_sample) == 1:
        ev_sample.append(["—", "—", "No events", "—", "—", "—"])
    story.append(
        _styled_table(
            [[_p(c, styles["cell"]) for c in r] for r in ev_sample],
            [18 * mm, 14 * mm, 34 * mm, 34 * mm, 42 * mm, 28 * mm],
        )
    )

    story.append(_p("4. Cross-Record Correlations", styles["h1"]))
    for c in snap["correlations"]:
        story.append(_p(f"[{c['grade']}] {c['title']}", styles["h2"]))
        story.append(_p(f"{c['explanation']} Limitation: {c['limitations'] or '—'}", styles["body"]))

    story.append(_p("5. Evidence Integrity & Chain of Custody", styles["h1"]))
    coc_rows = [["Timestamp", "Event Type", "Description", "SHA-256"]]
    for ce in snap["chain_of_custody"][:25]:
        coc_rows.append([ce["timestamp"][:19], ce["event_type"], ce["description"], ce["sha256"]])
    if len(coc_rows) == 1:
        coc_rows.append(["—", "No chain events", "—", "—"])
    story.append(
        _styled_table(
            [[_p(c, styles["cell"]) for c in r] for r in coc_rows],
            [32 * mm, 36 * mm, 72 * mm, 30 * mm],
        )
    )

    story.append(_p("6. Coverage Analysis", styles["h1"]))
    for m in snap["coverage_manifests"]:
        story.append(
            _p(
                f"Classification: {m['classification']} | {m['observed_start']} → {m['observed_end']} | "
                f"Gaps: {len(m['gaps'])}. Note: Missing records do not prove absence of activity.",
                styles["body"],
            )
        )


def _append_apci_sections(story: list, snap: dict, styles: dict) -> None:
    story.append(_p("Table of Contents", styles["h1"]))
    for item in [
        "1. APCI Methodology",
        "2. Proof-Carrying Claims",
        "3. Assumption Ledger",
        "4. Interpretation Sweep",
        "5. Counter-Evidence & Alternative Explanations",
        "6. Assumption Unlock Value (AUV) Prioritisation",
        "7. Final Analytical Assessment",
    ]:
        story.append(_p(item, styles["body"]))

    story.append(_p("1. APCI Methodology", styles["h1"]))
    story.append(
        _p(
            "Assumption-Aware, Proof-Carrying Investigation (APCI) binds every analytical finding to "
            "cryptographically hashed source evidence, explicit assumptions, deterministic Interpretation "
            "Sweeps, Semantic Ceilings (maximum permissible conclusions), and ROBUST/FRAGILE/BLOCKED labels.",
            styles["body"],
        )
    )

    story.append(_p("2. Proof-Carrying Claims", styles["h1"]))
    for c in snap["claims"]:
        story.append(_p(f"[{c['robustness']}] {c['title']} (v{c['version']})", styles["h2"]))
        story.append(_p(f"Permitted Statement: {c['permitted_statement']}", styles["body"]))
        story.append(_p(f"Semantic Ceiling: {c['semantic_ceiling']}", styles["body"]))
        story.append(_p(f"Classification Reason: {c['robustness_explanation']}", styles["body"]))
        for l in c["evidence_links"]:
            story.append(
                _p(f"  • Proof: {l['provenance']} | SHA-256: {l['sha256'][:20]}...", styles["body"])
            )

    story.append(_p("3. Assumption Ledger", styles["h1"]))
    as_rows = [["Category", "Status", "Description", "Impact if False"]]
    for a in snap["assumptions_summary"]:
        as_rows.append([a["category"], a["status"], a["description"], a["impact"]])
    if len(as_rows) == 1:
        as_rows.append(["—", "—", "No assumptions recorded", "—"])
    story.append(
        _styled_table(
            [[_p(c, styles["cell"]) for c in r] for r in as_rows],
            [34 * mm, 24 * mm, 56 * mm, 56 * mm],
        )
    )

    story.append(_p("4. Interpretation Sweep & 5. Counter-Evidence", styles["h1"]))
    for c in snap["claims"]:
        for sw in c["sweeps"]:
            for sc in sw["scenarios"]:
                story.append(
                    _p(
                        f"[{ 'SURVIVES' if sc['survives'] else 'FAILS' }] {sc['key']}: {sc['outcome']}",
                        styles["body"],
                    )
                )
        for ce in c["counter_evidence"]:
            story.append(
                _p(f"Counter-Evidence [{ce['severity']}]: {ce['title']} — {ce['description']}", styles["body"])
            )

    story.append(_p("6. Assumption Unlock Value (AUV) Prioritisation", styles["h1"]))
    story.append(
        _p(
            "AUV is a configurable heuristic prioritisation aid for evidence requests—not a probability or guilt score.",
            styles["body"],
        )
    )
    auv_rows = [["Priority", "AUV Score", "Request Title", "Resolves BLOCKED"]]
    for a in snap["auv_rankings"]:
        auv_rows.append([a["priority"], a["score"], a["title"], "Yes" if a["resolves_blocking"] else "No"])
    if len(auv_rows) == 1:
        auv_rows.append(["—", "—", "No AUV rankings generated", "—"])
    story.append(
        _styled_table(
            [[_p(c, styles["cell"]) for c in r] for r in auv_rows],
            [24 * mm, 24 * mm, 92 * mm, 30 * mm],
        )
    )

    story.append(_p("7. Final Analytical Assessment", styles["h1"]))
    counts = {"ROBUST": 0, "FRAGILE": 0, "BLOCKED": 0}
    for c in snap["claims"]:
        counts[c["robustness"]] = counts.get(c["robustness"], 0) + 1
    story.append(
        _p(
            f"Summary Counts — ROBUST: {counts['ROBUST']} | FRAGILE: {counts['FRAGILE']} | "
            f"BLOCKED: {counts['BLOCKED']}. Human investigators remain responsible for all decisions.",
            styles["body"],
        )
    )
