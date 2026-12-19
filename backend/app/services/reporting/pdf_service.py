"""ReportLab PDF generator for Forensic Evidence Summaries and Analytics Reports."""

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#142C49")
BLUE = colors.HexColor("#244B75")
SLATE = colors.HexColor("#26364A")
MUTED = colors.HexColor("#718096")
LIGHT_BG = colors.HexColor("#F4F7FB")
SUCCESS = colors.HexColor("#16865B")
WARNING = colors.HexColor("#D99A28")
DANGER = colors.HexColor("#C74747")


def _qr_flowable(data: str, size_mm: float = 28) -> RLImage:
    qr = qrcode.QRCode(box_size=6, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    pil_img = qr.make_image(fill_color="#142C49", back_color="white")
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)
    return RLImage(buf, width=size_mm * mm, height=size_mm * mm)


def _header_styles():
    styles = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("NTitle", parent=styles["Heading1"], fontSize=18, textColor=colors.white, spaceAfter=2),
        "subtitle": ParagraphStyle("NSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#CBD5E1")),
        "h2": ParagraphStyle("NH2", parent=styles["Heading2"], fontSize=12, textColor=NAVY, spaceBefore=10, spaceAfter=4),
        "body": ParagraphStyle("NBody", parent=styles["Normal"], fontSize=8.5, textColor=SLATE, leading=11),
        "small": ParagraphStyle("NSmall", parent=styles["Normal"], fontSize=7.2, textColor=MUTED, leading=9.5),
        "warn": ParagraphStyle("NWarn", parent=styles["Normal"], fontSize=8, textColor=DANGER, leading=10.5),
    }


def generate_evidence_pdf(test_record, verification: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=14 * mm
    )
    st = _header_styles()
    story: List[Any] = []

    # Navy Banner Header
    banner_data = [[
        Paragraph("NIRIKSHAK — FORENSIC EVIDENCE SUMMARY", st["title"]),
        _qr_flowable(f"/verify?evidence_id={test_record.evidence_id}", size_mm=22),
    ]]
    banner = Table(banner_data, colWidths=[148 * mm, 32 * mm])
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(banner)
    story.append(Spacer(1, 5 * mm))

    # Disclaimer strip
    disc = Table([[Paragraph(
        "<b>SCIENTIFIC DISCLAIMER:</b> Presumptive field-test result only. Laboratory confirmatory testing is required. "
        + ("<b>DEMO RECORD:</b> Synthetic demonstration data / profile." if test_record.is_demo_record else ""),
        st["warn"]
    )]], colWidths=[180 * mm])
    disc.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF5F5")),
        ("BOX", (0, 0), (-1, -1), 0.75, DANGER),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(disc)
    story.append(Spacer(1, 4 * mm))

    # Case & Test Metadata
    story.append(Paragraph("1. Case &amp; Field Test Identification", st["h2"]))
    loc = test_record.location_snapshot or {}
    meta_rows = [
        ["Evidence ID", test_record.evidence_id, "Case Number", test_record.case.case_number],
        ["Sample Reference", test_record.sample.sample_reference_id if test_record.sample else "—", "Record Version", f"v{test_record.record_version}"],
        ["Officer", f"{test_record.officer.full_name} ({test_record.officer.operator_id})", "Assigned Unit", test_record.unit.name if test_record.unit else "—"],
        ["Test Kit", f"{test_record.kit.name} ({test_record.kit.kit_code})", "Batch / Lot", test_record.kit_batch_number or "—"],
        ["Location", test_record.case.location_name, "Location Source", test_record.case.location_source],
        ["Coordinates", f"{loc.get('latitude')}, {loc.get('longitude')}" if loc.get("latitude") is not None else "Not captured", "GPS Accuracy", f"±{loc.get('accuracy_m')} m" if loc.get("accuracy_m") else "—"],
        ["Machine Outcome", test_record.machine_outcome or "UNANALYSED", "Review Status", test_record.review_status],
        ["Human Outcome", test_record.human_reviewed_outcome or "Pending review", "Integrity Status", verification.get("overall_status", "UNKNOWN")],
    ]
    tbl = Table(meta_rows, colWidths=[31 * mm, 60 * mm, 31 * mm, 58 * mm])
    tbl.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
        ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
        ("TEXTCOLOR", (0, 0), (0, -1), NAVY),
        ("TEXTCOLOR", (2, 0), (2, -1), NAVY),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(tbl)

    # Embedded Images (Original & Calibrated)
    from app.core.config import BACKEND_ROOT
    def _rp(sp: str) -> Path:
        pp = Path(sp)
        return pp if pp.is_absolute() else (BACKEND_ROOT / sp.replace("\\", "/"))

    orig = next((i for i in test_record.images if i.image_role == "ORIGINAL"), None)
    cal_img = next((i for i in reversed(test_record.images) if i.image_role == "CALIBRATED"), None)
    if orig and _rp(orig.storage_path).exists():
        story.append(Paragraph("2. Photographic Evidence (Immutable Original &amp; Calibrated Copy)", st["h2"]))
        img_cells = [[RLImage(str(_rp(orig.storage_path)), width=82 * mm, height=54 * mm, kind="proportional")]]
        lbl_cells = [[Paragraph(f"<b>ORIGINAL IMMUTABLE IMAGE</b><br/>SHA-256: {orig.sha256_hash[:24]}…", st["small"])]]
        widths = [90 * mm]
        if cal_img and _rp(cal_img.storage_path).exists():
            img_cells[0].append(RLImage(str(_rp(cal_img.storage_path)), width=82 * mm, height=54 * mm, kind="proportional"))
            lbl_cells[0].append(Paragraph("<b>CALIBRATED ANALYSIS COPY</b><br/>Stored separately from original evidence.", st["small"]))
            widths.append(90 * mm)
        img_tbl = Table(img_cells + lbl_cells, colWidths=widths)
        img_tbl.setStyle(TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(img_tbl)

    # Analysis Details
    latest_analysis = next((a for a in reversed(test_record.analysis_results) if a.is_latest), None)
    if latest_analysis:
        story.append(Paragraph("3. Colorimetric Analysis &amp; Calibration Summary", st["h2"]))
        mlab = latest_analysis.measured_lab or {}
        a_rows = [
            ["Algorithm Version", latest_analysis.algorithm_version, "Classifier Mode", latest_analysis.classifier_mode],
            ["Image Quality", latest_analysis.image_quality_status, "Calibration Status", latest_analysis.calibration_status],
            ["Measured CIELAB", f"L*={mlab.get('L','—')}, a*={mlab.get('a','—')}, b*={mlab.get('b','—')}", "Confidence / Uncertainty", f"{latest_analysis.confidence_score if latest_analysis.confidence_score is not None else '—'} / {latest_analysis.uncertainty_score if latest_analysis.uncertainty_score is not None else '—'}"],
        ]
        atbl = Table(a_rows, colWidths=[34 * mm, 56 * mm, 36 * mm, 54 * mm])
        atbl.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
            ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(atbl)
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(f"<b>Decision Rationale:</b> {latest_analysis.decision_rationale}", st["body"]))

    # Cryptographic Verification
    story.append(Paragraph("4. Cryptographic Integrity Verification", st["h2"]))
    checks = verification.get("checks", {})
    c_rows = [
        ["Original Image SHA-256", (orig.sha256_hash if orig else "—")],
        ["Manifest SHA-256", checks.get("manifest_hash", {}).get("stored") or "—"],
        ["Signing Key ID (Ed25519)", checks.get("signature", {}).get("key_id") or "—"],
        ["Image Hash Check", checks.get("image_hash", {}).get("status", "—")],
        ["Signature Check", checks.get("signature", {}).get("status", "—")],
        ["Audit Chain Check", checks.get("audit_chain", {}).get("status", "—")],
        ["Overall Status", verification.get("overall_status", "UNKNOWN")],
    ]
    ctbl = Table(c_rows, colWidths=[45 * mm, 135 * mm])
    ctbl.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 7.4),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    story.append(ctbl)
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(verification.get("limitations", ""), st["small"]))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        f"Generated by NIRIKSHAK (MHA / NCB Problem Statement 26231) on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}.",
        st["small"],
    ))

    doc.build(story)
    return buf.getvalue()


def generate_analytics_pdf(summary: Dict[str, Any], period_label: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=14 * mm
    )
    st = _header_styles()
    story: List[Any] = []

    banner = Table([[Paragraph("NIRIKSHAK — AGGREGATE ANALYTICS &amp; OPERATIONS REPORT", st["title"])]], colWidths=[180 * mm])
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(banner)
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        f"Report Period: <b>{period_label}</b> &nbsp;|&nbsp; Generated: <b>{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</b>",
        st["body"],
    ))
    story.append(Spacer(1, 3 * mm))

    kpis = [
        ["Metric", "Count", "Metric", "Count"],
        ["Total Registered Tests", str(summary.get("total_tests", 0)), "Pending Reviews", str(summary.get("pending_reviews", 0))],
        ["Positive (Presumptive)", str(summary.get("positive_count", 0)), "Verified Evidence Records", str(summary.get("verified_count", 0))],
        ["Negative (Presumptive)", str(summary.get("negative_count", 0)), "Integrity Failures", str(summary.get("integrity_failures", 0))],
        ["Inconclusive / Manual Review", str(summary.get("inconclusive_count", 0)), "Pending Sync Records", str(summary.get("pending_sync_count", 0))],
    ]
    ktbl = Table(kpis, colWidths=[60 * mm, 30 * mm, 60 * mm, 30 * mm])
    ktbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(ktbl)

    unit_rows = [["Unit Code / Name", "Total Tests", "Inconclusive", "Pending Review"]]
    for u in summary.get("by_unit", []):
        unit_rows.append([u.get("unit_name", "Unassigned"), str(u.get("count", 0)), str(u.get("inconclusive", 0)), str(u.get("pending", 0))])
    if len(unit_rows) > 1:
        story.append(Paragraph("Organisational Unit Breakdown", st["h2"]))
        utbl = Table(unit_rows, colWidths=[90 * mm, 30 * mm, 30 * mm, 30 * mm])
        utbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(utbl)

    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        "<b>Privacy &amp; Scientific Notice:</b> Aggregate operational statistics contain no personal identifying case data. "
        "All field test outcomes are presumptive only and require laboratory confirmatory analysis. Demonstration records are included when DEMO_MODE is active.",
        st["small"],
    ))
    doc.build(story)
    return buf.getvalue()
