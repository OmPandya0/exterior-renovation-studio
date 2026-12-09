from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.cost_estimates import estimate_lines
from app.api.routes.projects import find_project
from app.core.config import settings
from app.models.ai_refinement import AiRefinement
from app.models.building_region import BuildingRegion
from app.models.image_asset import ImageAsset
from app.models.material_quantity import MaterialQuantity
from app.models.render import Render, RenderStatus
from app.models.region_measurement import RegionMeasurement
from app.services.image_storage import ImageStorage
from app.services.render_storage import RenderStorage


def money(value: Any) -> str:
    return "Not configured" if value is None else f"₹{float(value):,.2f}"


def safe_path(value: str | None, storage: ImageStorage) -> Path | None:
    if not value:
        return None
    try:
        raw = Path(value)
        if raw.parts[:2] == ("data", "projects"):
            path = storage.resolve_asset(value)
        else:
            path = (storage.root / raw).resolve()
            if storage.root not in path.parents:
                return None
    except Exception:
        return None
    return path if path.is_file() else None


def build_report(session: Session, project_id: str) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="PDF reporting requires the installed ReportLab dependency") from exc
    project = find_project(session, project_id)
    images = list(session.scalars(select(ImageAsset).where(ImageAsset.project_id == project.id).order_by(ImageAsset.created_at)).all())
    regions = list(session.scalars(select(BuildingRegion).where(BuildingRegion.project_id == project.id).order_by(BuildingRegion.created_at)).all())
    measurements = {item.region_id: item for item in session.scalars(select(RegionMeasurement).where(RegionMeasurement.project_id == project.id)).all()}
    quantities = list(session.scalars(select(MaterialQuantity).where(MaterialQuantity.project_id == project.id)).all())
    lines = estimate_lines(session, project.id)
    storage = ImageStorage(settings.storage_root)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontSize=23, leading=28, textColor=colors.HexColor("#315D57")))
    styles.add(ParagraphStyle(name="SectionTitle", parent=styles["Heading1"], fontSize=16, leading=20, textColor=colors.HexColor("#315D57")))
    styles.add(ParagraphStyle(name="Small", parent=styles["BodyText"], fontSize=8, leading=10, textColor=colors.HexColor("#61706F")))
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=16 * mm, leftMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title=f"Renovation report - {project.name}")
    story: list[Any] = [Paragraph("Exterior Renovation Studio", styles["ReportTitle"]), Paragraph("Multi-image renovation report", styles["Heading2"]), Spacer(1, 8)]
    overview = [["Project", project.name], ["Project ID", project.id], ["Generated", datetime.now(timezone.utc).strftime("%Y-%m-%d")], ["Project images", str(len(images))], ["Building scope", "ONE physical building only"]]
    story.append(Table(overview, colWidths=[42 * mm, 135 * mm], style=TableStyle([["BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF5F3")], ["GRID", (0, 0), (-1, -1), .3, colors.HexColor("#D8E4E0")], ["FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"], ["PADDING", (0, 0), (-1, -1), 6]])))
    story += [Spacer(1, 10), Paragraph("This renovation project is intended for ONE building only. Measurements are approximate and depend on user inputs, references or assumptions. Multiple photographs may show the same physical surface; duplicate surfaces should be excluded from project totals. Material rates are configurable demonstration rates, and AI images are conceptual previews.", styles["BodyText"]), PageBreak()]
    for index, image in enumerate(images, start=1):
        image_regions = [region for region in regions if region.image_asset_id == image.id]
        image_ids = {region.id for region in image_regions}
        image_quantities = [quantity for quantity in quantities if quantity.region_id in image_ids]
        image_lines = [line for line in lines if line["image_id"] == image.id]
        original = safe_path(image.storage_path, storage)
        render = session.scalar(select(Render).where(Render.project_id == project.id, Render.image_asset_id == image.id, Render.status == RenderStatus.SUCCEEDED.value).order_by(Render.created_at.desc()))
        render_path = safe_path(render.output_path, storage) if render else None
        refinement = session.scalar(select(AiRefinement).where(AiRefinement.project_id == project.id, AiRefinement.image_asset_id == image.id, AiRefinement.status == "succeeded").order_by(AiRefinement.created_at.desc()))
        ai_path = safe_path(refinement.output_path, storage) if refinement else None
        story += [Paragraph(f"Image {index}: {image.display_name}", styles["SectionTitle"]), Paragraph(f"Original filename: {image.original_filename}", styles["Small"])]
        for label, path in (("Original photograph", original), ("Material overlay preview", render_path), ("AI-generated conceptual result", ai_path)):
            story.append(Paragraph(label, styles["Heading3"]))
            story.append(Image(str(path), width=170 * mm, height=95 * mm, kind="proportional") if path else Paragraph("Not generated", styles["Small"]))
            story.append(Spacer(1, 4))
        measurement_rows = [["Region", "Type", "Measurement", "Status", "Totals"]]
        for region in image_regions:
            measurement = measurements.get(region.id)
            if measurement is None:
                value, status = "Not measured", "unmeasured"
            elif measurement.linear_length_m is not None:
                value, status = f"{float(measurement.linear_length_m):.2f} m", measurement.measurement_status
            else:
                value, status = f"{float(measurement.net_area_m2 or measurement.area_m2 or measurement.surface_area_m2 or 0):.2f} m²", measurement.measurement_status
            measurement_rows.append([region.name, region.region_type.replace("_", " "), value, status, "Included" if region.include_in_project_totals else "Excluded"])
        story += [Paragraph("Image measurements and regions", styles["Heading2"]), Table(measurement_rows, repeatRows=1, colWidths=[38 * mm, 32 * mm, 35 * mm, 30 * mm, 42 * mm], style=TableStyle([["BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#315D57")], ["TEXTCOLOR", (0, 0), (-1, 0), colors.white], ["GRID", (0, 0), (-1, -1), .25, colors.HexColor("#D8E4E0")], ["FONTSIZE", (0, 0), (-1, -1), 7], ["PADDING", (0, 0), (-1, -1), 4]]))]
        quantity_rows = [["Region", "Material", "Required", "Unit", "Status"]]
        for quantity in image_quantities:
            line = next((item for item in image_lines if item["region_id"] == quantity.region_id and item["material_id"] == quantity.material_id), None)
            quantity_rows.append([line["region_name"] if line else "—", line["material_name"] if line else "—", "Not calculated" if quantity.final_quantity is None else f"{float(quantity.final_quantity):.2f}", quantity.quantity_unit, quantity.status])
        story += [Paragraph("Material quantities", styles["Heading2"]), Table(quantity_rows, repeatRows=1, colWidths=[42 * mm, 45 * mm, 32 * mm, 30 * mm, 28 * mm], style=TableStyle([["BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#315D57")], ["TEXTCOLOR", (0, 0), (-1, 0), colors.white], ["GRID", (0, 0), (-1, -1), .25, colors.HexColor("#D8E4E0")], ["FONTSIZE", (0, 0), (-1, -1), 7], ["PADDING", (0, 0), (-1, -1), 4]]))]
        cost_rows = [["Region", "Material", "Material cost", "Labour cost", "Total"]]
        for line in image_lines:
            cost_rows.append([line["region_name"], line["material_name"], money(line["material_cost"]), money(line["labour_cost"]), money(line["total_cost"])])
        story += [Paragraph("Image cost estimate", styles["Heading2"]), Table(cost_rows, repeatRows=1, colWidths=[42 * mm, 45 * mm, 30 * mm, 30 * mm, 30 * mm], style=TableStyle([["BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#315D57")], ["TEXTCOLOR", (0, 0), (-1, -1), colors.white], ["GRID", (0, 0), (-1, -1), .25, colors.HexColor("#D8E4E0")], ["FONTSIZE", (0, 0), (-1, -1), 7], ["PADDING", (0, 0), (-1, -1), 4]])), PageBreak()]
    included = [line for line in lines if line["include_in_project_totals"]]
    material_total = sum((line["material_cost"] or 0 for line in included), 0)
    labour_total = sum((line["labour_cost"] or 0 for line in included), 0)
    included_region_ids = {region.id for region in regions if region.include_in_project_totals}
    measured_area_total = sum((measurement.net_area_m2 or measurement.area_m2 or measurement.surface_area_m2 or 0 for region_id, measurement in measurements.items() if region_id in included_region_ids and measurement.measurement_status == "confirmed"), 0)
    measured_length_total = sum((measurement.linear_length_m or 0 for region_id, measurement in measurements.items() if region_id in included_region_ids and measurement.measurement_status == "confirmed"), 0)
    summary_rows = [["Source image", "Region", "Material", "Total"]] + [[line["image_name"] + (" (excluded)" if not line["include_in_project_totals"] else ""), line["region_name"], line["material_name"], money(line["total_cost"])] for line in lines]
    story += [Paragraph("Consolidated project estimation", styles["SectionTitle"]), Paragraph("Only included entries contribute to the totals below. Excluded duplicate surfaces remain in their image sections.", styles["BodyText"]), Table([["Confirmed included area", f"{float(measured_area_total):.2f} m²"], ["Confirmed included length", f"{float(measured_length_total):.2f} m"]], colWidths=[125 * mm, 42 * mm], style=TableStyle([["GRID", (0, 0), (-1, -1), .3, colors.HexColor("#D8E4E0")], ["ALIGN", (1, 0), (1, -1), "RIGHT"], ["PADDING", (0, 0), (-1, -1), 6]])), Spacer(1, 8), Table(summary_rows, repeatRows=1, colWidths=[42 * mm, 42 * mm, 48 * mm, 35 * mm], style=TableStyle([["BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#315D57")], ["TEXTCOLOR", (0, 0), (-1, 0), colors.white], ["GRID", (0, 0), (-1, -1), .25, colors.HexColor("#D8E4E0")], ["FONTSIZE", (0, 0), (-1, -1), 7], ["PADDING", (0, 0), (-1, -1), 4]])), Spacer(1, 10), Table([["Material costs", money(material_total)], ["Labour costs", money(labour_total)], ["Grand total", money(material_total + labour_total)]], colWidths=[125 * mm, 42 * mm], style=TableStyle([["GRID", (0, 0), (-1, -1), .3, colors.HexColor("#D8E4E0")], ["ALIGN", (1, 0), (1, -1), "RIGHT"], ["BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#EAF4EF")], ["FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"], ["PADDING", (0, 0), (-1, -1), 7]]))]
    def footer(canvas: Any, document: Any) -> None:
        canvas.saveState(); canvas.setFont("Helvetica", 8); canvas.setFillColor(colors.HexColor("#71807D")); canvas.drawString(16 * mm, 9 * mm, project.name); canvas.drawRightString(194 * mm, 9 * mm, f"Page {document.page}"); canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
