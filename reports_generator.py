"""Downloadable PDF detection report generator built with ReportLab."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

FOREST = colors.HexColor("#166534")
FRESH = colors.HexColor("#22C55E")
MINT_BG = colors.HexColor("#F0FDF4")
GOLD = colors.HexColor("#CA8A04")
SLATE = colors.HexColor("#1E293B")
MUTED = colors.HexColor("#64748B")
DANGER = colors.HexColor("#B91C1C")
BORDER = colors.HexColor("#CBD5E1")


def generate_detection_pdf(detection, static_dir: Path, report_dir: Path, lang: str = "en") -> Path:
    """Create a branded PDF detection report and return the absolute output Path."""
    report_dir.mkdir(parents=True, exist_ok=True)
    pdf_filename = f"agroai_report_{detection.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    pdf_path = report_dir / pdf_filename

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=f"AgroAI Report #{detection.id}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("AgroTitle", parent=styles["Heading1"], fontSize=18, textColor=colors.white, spaceAfter=2)
    subtitle_style = ParagraphStyle("AgroSubtitle", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#DCFCE7"))
    section_style = ParagraphStyle("AgroSection", parent=styles["Heading2"], fontSize=11.5, textColor=FOREST, spaceBefore=10, spaceAfter=4)
    body_style = ParagraphStyle("AgroBody", parent=styles["Normal"], fontSize=9.2, leading=13, textColor=SLATE)
    muted_style = ParagraphStyle("AgroMuted", parent=styles["Normal"], fontSize=8.2, leading=11, textColor=MUTED)
    warn_style = ParagraphStyle("AgroWarn", parent=styles["Normal"], fontSize=8.8, leading=12, textColor=colors.HexColor("#92400E"))

    story = []

    # Header banner
    header_data = [
        [
            Paragraph("AgroAI — Crop Disease Detection Report", title_style),
            Paragraph(
                f"<b>Report ID:</b> #{detection.id}<br/>"
                f"<b>Date:</b> {detection.detected_at.strftime('%Y-%m-%d %H:%M UTC')}",
                ParagraphStyle("HdrRight", parent=subtitle_style, alignment=2),
            ),
        ],
        [
            Paragraph("AI-Powered Crop Disease Detection &amp; Smart Agriculture Assistant", subtitle_style),
            Paragraph(
                f"<b>Farmer:</b> {detection.user.full_name if detection.user else 'N/A'}",
                ParagraphStyle("HdrRight2", parent=subtitle_style, alignment=2),
            ),
        ],
    ]
    header_table = Table(header_data, colWidths=[11.8 * cm, 6.0 * cm])
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), FOREST),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, 0), 10),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
                ("ROUNDEDCORNERS", [6, 6, 6, 6]),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 12))

    # Resolve linked crop/disease/treatment
    crop_name = detection.crop.name if detection.crop else "Unidentified Crop"
    disease = detection.disease
    disease_name = disease.name if disease else detection.predicted_label
    severity = disease.severity_level if disease else "Unknown"
    status_label = "HEALTHY" if detection.is_healthy else "INFECTED"
    status_color = FOREST if detection.is_healthy else DANGER
    if detection.is_unknown_image:
        status_label = "UNKNOWN / NON-LEAF WARNING"
        status_color = GOLD

    # Image + core summary card
    image_cell = Paragraph("<i>Leaf image unavailable</i>", muted_style)
    if detection.image and detection.image.file_path:
        img_full_path = static_dir / detection.image.file_path
        if img_full_path.exists():
            try:
                rl_img = RLImage(str(img_full_path), width=5.6 * cm, height=5.6 * cm, kind="proportional")
                image_cell = rl_img
            except Exception:
                pass

    summary_rows = [
        [Paragraph("<b>Crop</b>", muted_style), Paragraph(crop_name, body_style)],
        [Paragraph("<b>Predicted Disease</b>", muted_style), Paragraph(f"<b>{disease_name}</b>", body_style)],
        [
            Paragraph("<b>Status</b>", muted_style),
            Paragraph(f"<font color='{status_color.hexval()}'><b>{status_label}</b></font>", body_style),
        ],
        [Paragraph("<b>Confidence Score</b>", muted_style), Paragraph(f"<b>{detection.confidence_score:.2f}%</b>", body_style)],
        [Paragraph("<b>Severity Level</b>", muted_style), Paragraph(severity, body_style)],
        [Paragraph("<b>Model Version</b>", muted_style), Paragraph(detection.model_version or "N/A", muted_style)],
    ]
    summary_table = Table(summary_rows, colWidths=[3.8 * cm, 7.6 * cm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), MINT_BG),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )

    top_grid = Table([[image_cell, summary_table]], colWidths=[6.2 * cm, 11.6 * cm])
    top_grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (0, 0), "CENTER"),
                ("BOX", (0, 0), (0, 0), 0.5, BORDER),
                ("TOPPADDING", (0, 0), (0, 0), 6),
                ("BOTTOMPADDING", (0, 0), (0, 0), 6),
            ]
        )
    )
    story.append(top_grid)
    story.append(Spacer(1, 8))

    # Confidence warnings
    if detection.is_low_confidence or detection.is_unknown_image:
        warn_parts = []
        if detection.is_unknown_image:
            warn_parts.append(
                "Warning: The uploaded image showed low foliage characteristics and may not be a supported crop leaf."
            )
        if detection.is_low_confidence:
            warn_parts.append(
                "Warning: Prediction confidence is below the reliability threshold. Please retake the photo in daylight "
                "or consult an agricultural specialist."
            )
        warn_box = Table([[Paragraph("<b>Advisory:</b> " + " ".join(warn_parts), warn_style)]], colWidths=[17.8 * cm])
        warn_box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEF9C3")),
                    ("BOX", (0, 0), (-1, -1), 0.8, GOLD),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        story.append(warn_box)
        story.append(Spacer(1, 6))

    # Top predictions table
    top_preds = detection.top_predictions[:3]
    if top_preds:
        story.append(Paragraph("Top CNN Predictions", section_style))
        pred_data = [["Rank", "Class Label", "Confidence (%)"]]
        for i, p in enumerate(top_preds, start=1):
            pred_data.append([str(i), p.get("label", p.get("class_name", "")), f"{float(p.get('confidence', 0)):.2f}%"])
        pred_table = Table(pred_data, colWidths=[1.6 * cm, 12.6 * cm, 3.6 * cm])
        pred_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), FOREST),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                    ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, MINT_BG]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("ALIGN", (0, 0), (0, -1), "CENTER"),
                    ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                ]
            )
        )
        story.append(pred_table)

    # Disease information
    if disease:
        story.append(Paragraph("Disease Overview &amp; Symptoms", section_style))
        story.append(Paragraph(f"<b>Description:</b> {disease.description}", body_style))
        story.append(Spacer(1, 4))
        story.append(Paragraph(f"<b>Symptoms:</b> {disease.symptoms}", body_style))
        if disease.causes:
            story.append(Spacer(1, 4))
            story.append(Paragraph(f"<b>Possible Causes:</b> {disease.causes}", body_style))
        if disease.prevention_methods:
            story.append(Spacer(1, 4))
            story.append(Paragraph(f"<b>Prevention Methods:</b> {disease.prevention_methods}", body_style))

        tr = disease.treatment
        if tr:
            story.append(Paragraph("Smart Treatment Recommendations", section_style))
            tr_rows = [
                ["Category", "Guidance"],
                ["Management Practices", Paragraph(tr.management_practices, body_style)],
                ["Organic Treatment Options", Paragraph(tr.organic_treatment, body_style)],
                ["General Chemical Guidance", Paragraph(tr.chemical_guidance, body_style)],
                ["Preventive Practices", Paragraph(tr.preventive_practices, body_style)],
                ["Irrigation & Crop Care", Paragraph(tr.irrigation_care, body_style)],
            ]
            tr_table = Table(tr_rows, colWidths=[4.6 * cm, 13.2 * cm])
            tr_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), FOREST),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
                        ("TEXTCOLOR", (0, 1), (0, -1), FOREST),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.6),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, MINT_BG]),
                        ("LEFTPADDING", (0, 0), (-1, -1), 7),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(tr_table)
            story.append(Spacer(1, 8))
            if tr.safety_note:
                story.append(Paragraph(f"<b>Safety Disclaimer:</b> {tr.safety_note}", warn_style))
            if tr.reviewed_source:
                story.append(Spacer(1, 3))
                story.append(Paragraph(f"<i>Reference: {tr.reviewed_source}</i>", muted_style))

    story.append(Spacer(1, 14))
    story.append(HRFlowable(width="100%", thickness=0.6, color=BORDER))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "Generated by AgroAI (AI Crop Disease Detection &amp; Smart Agriculture Assistant). "
            "This report is intended for decision support and educational use; consult local agricultural extension officers for field confirmation.",
            muted_style,
        )
    )

    doc.build(story)
    return pdf_path
