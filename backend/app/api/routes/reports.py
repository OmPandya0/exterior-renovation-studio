from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.cost_estimates import estimate_lines
from app.api.routes.projects import find_project
from app.core.config import settings
from app.db.session import get_db
from app.models.building_region import BuildingRegion
from app.models.image_asset import ImageAsset
from app.models.material_quantity import MaterialQuantity
from app.models.render import Render, RenderStatus
from app.models.region_measurement import RegionMeasurement
from app.services.image_storage import ImageStorage
from app.services.render_storage import RenderStorage
from app.services.multi_image_report import build_report

router = APIRouter(tags=["reports"])


def money(value: Any) -> str:
    return f"₹{float(value or 0):,.2f}"


def make_report(session: Session, project_id: str) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_RIGHT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="PDF reporting requires the installed ReportLab dependency") from exc

    project = find_project(session, project_id)
    regions = list(session.scalars(select(BuildingRegion).where(BuildingRegion.project_id == project.id).order_by(BuildingRegion.created_at)).all())
    measurements = {item.region_id: item for item in session.scalars(select(RegionMeasurement).where(RegionMeasurement.project_id == project.id)).all()}
    quantities = list(session.scalars(select(MaterialQuantity).where(MaterialQuantity.project_id == project.id)).all())
    lines = estimate_lines(session, project.id)
    images = list(session.scalars(select(ImageAsset).where(ImageAsset.project_id == project.id).order_by(ImageAsset.created_at)).all())
    original = ImageStorage(settings.storage_root).resolve_asset(images[0].storage_path) if images else None
    render = session.scalar(select(Render).where(Render.project_id == project.id, Render.status == RenderStatus.SUCCEEDED.value).order_by(Render.created_at.desc()))
    rendered = RenderStorage(settings.storage_root).path_for(project.id, render.id) if render else None
    if rendered and not rendered.exists(): rendered = None

    buffer = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontSize=24, leading=29, textColor=colors.HexColor("#315D57"), spaceAfter=12))
    styles.add(ParagraphStyle(name="SectionTitle", parent=styles["Heading1"], fontSize=17, leading=21, textColor=colors.HexColor("#315D57"), spaceAfter=10))
    styles.add(ParagraphStyle(name="Small", parent=styles["BodyText"], fontSize=8, leading=11, textColor=colors.HexColor("#61706F")))
    styles.add(ParagraphStyle(name="Right", parent=styles["BodyText"], alignment=TA_RIGHT, fontSize=9))
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm, title=f"Renovation report - {project.name}")
    story: list[Any] = [Paragraph("Exterior Renovation Studio", styles["ReportTitle"]), Paragraph("Renovation estimation report", styles["Heading2"]), Spacer(1, 8), Table([["Project", project.name], ["Project ID", project.id], ["Generated", project.updated_at.strftime("%Y-%m-%d")], ["Identified regions", str(len(regions))]], colWidths=[42 * mm, 120 * mm], style=TableStyle([["BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF5F3")], ["GRID", (0, 0), (-1, -1), .3, colors.HexColor("#D8E4E0")], ["FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"], ["VALIGN", (0, 0), (-1, -1), "TOP"], ["PADDING", (0, 0), (-1, -1), 7]])), Spacer(1, 14)]
    if original and original.exists(): story.append(Image(str(original), width=170 * mm, height=110 * mm, kind="proportional"))
    else: story.append(Paragraph("No original house photograph is available for this project.", styles["Small"]))
    story += [Spacer(1, 8), Paragraph(project.description or "Project overview not provided.", styles["BodyText"]), PageBreak(), Paragraph("Redesigned preview", styles["SectionTitle"]), Paragraph("Any redesigned image shown here is a conceptual visualisation, not a construction specification.", styles["Small"]), Spacer(1, 8)]
    preview_data: list[Any] = []
    if original and original.exists(): preview_data.append(Image(str(original), width=78 * mm, height=62 * mm, kind="proportional"))
    else: preview_data.append(Paragraph("Original image unavailable", styles["Small"]))
    if rendered: preview_data.append(Image(str(rendered), width=78 * mm, height=62 * mm, kind="proportional"))
    else: preview_data.append(Paragraph("No redesigned render is available.", styles["Small"]))
    story += [Table([preview_data], colWidths=[82 * mm, 82 * mm], style=TableStyle([["VALIGN", (0, 0), (-1, -1), "TOP"], ["BOX", (0, 0), (-1, -1), .3, colors.HexColor("#D8E4E0")], ["INNERGRID", (0, 0), (-1, -1), .3, colors.HexColor("#D8E4E0")], ["PADDING", (0, 0), (-1, -1), 6]])), Spacer(1, 10), Paragraph("Assigned materials are listed in the quantity and cost sections below.", styles["Small"]), PageBreak(), Paragraph("Area and quantity estimation", styles["SectionTitle"])]
    measurement_rows = [["Component", "Method", "Value", "Status", "Provenance"]]
    for region in regions:
        measurement = measurements.get(region.id)
        value = "—" if not measurement else (f"{float(measurement.linear_length_m):.2f} m" if measurement.linear_length_m else f"{float(measurement.net_area_m2 or measurement.area_m2 or measurement.surface_area_m2 or 0):.2f} m²")
        measurement_rows.append([region.name, region.region_type.replace("_", " "), value, measurement.measurement_status if measurement else "unmeasured", measurement.provenance if measurement else "—"])
    story += [Table(measurement_rows, repeatRows=1, colWidths=[40 * mm, 32 * mm, 25 * mm, 25 * mm, 38 * mm], style=TableStyle([["BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#315D57")], ["TEXTCOLOR", (0, 0), (-1, 0), colors.white], ["GRID", (0, 0), (-1, -1), .25, colors.HexColor("#D8E4E0")], ["FONTSIZE", (0, 0), (-1, -1), 7], ["PADDING", (0, 0), (-1, -1), 5]])), Spacer(1, 12), Paragraph("Saved material quantities", styles["Heading2"])]
    quantity_rows = [["Region", "Material", "Base", "Wastage", "Required", "Unit"]]
    for quantity in quantities:
        line = next((item for item in lines if item["region_id"] == quantity.region_id and item["material_id"] == quantity.material_id), None)
        quantity_rows.append([line["region_name"] if line else "—", line["material_name"] if line else "—", f"{float(quantity.base_quantity or 0):.2f}", f"{float(quantity.wastage_quantity or 0):.2f}", f"{float(quantity.final_quantity or 0):.2f}", quantity.quantity_unit])
    story += [Table(quantity_rows, repeatRows=1, colWidths=[38 * mm, 38 * mm, 24 * mm, 24 * mm, 26 * mm, 25 * mm], style=TableStyle([["BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#315D57")], ["TEXTCOLOR", (0, 0), (-1, 0), colors.white], ["GRID", (0, 0), (-1, -1), .25, colors.HexColor("#D8E4E0")], ["FONTSIZE", (0, 0), (-1, -1), 7], ["PADDING", (0, 0), (-1, -1), 5]])), PageBreak(), Paragraph("Cost estimation", styles["SectionTitle"])]
    cost_rows = [["Building section", "Material", "Required", "Material cost", "Labour", "Labour cost", "Total"]]
    for line in lines:
        quantity_text = f"{float(line['quantity'] or 0):.2f} {line['quantity_unit']}"
        labour_text = f"{line['labour_method']} @ {money(line['labour_rate'])}"
        cost_rows.append([line["region_name"], line["material_name"], quantity_text, money(line["material_cost"]), labour_text, money(line["labour_cost"]), money(line["total_cost"])])
    estimate = {"material_total": sum((line["material_cost"] or 0 for line in lines), 0), "labour_total": sum((line["labour_cost"] or 0 for line in lines), 0)}
    estimate["grand_total"] = estimate["material_total"] + estimate["labour_total"]
    story += [Table(cost_rows, repeatRows=1, colWidths=[30 * mm, 31 * mm, 25 * mm, 25 * mm, 31 * mm, 25 * mm, 25 * mm], style=TableStyle([["BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#315D57")], ["TEXTCOLOR", (0, 0), (-1, 0), colors.white], ["GRID", (0, 0), (-1, -1), .25, colors.HexColor("#D8E4E0")], ["FONTSIZE", (0, 0), (-1, -1), 6.5], ["PADDING", (0, 0), (-1, -1), 4]])), Spacer(1, 12), Table([["Overall material cost", money(estimate["material_total"])], ["Overall labour cost", money(estimate["labour_total"])], ["Grand total", money(estimate["grand_total"])]], colWidths=[100 * mm, 45 * mm], style=TableStyle([["ALIGN", (1, 0), (1, -1), "RIGHT"], ["GRID", (0, 0), (-1, -1), .3, colors.HexColor("#D8E4E0")], ["BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#EAF4EF")], ["FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"], ["PADDING", (0, 0), (-1, -1), 7]])), PageBreak(), Paragraph("Assumptions and limitations", styles["SectionTitle"]), Paragraph("Measurements are approximate and depend on the supplied project information. Direct measurements are user-provided. Reference-based measurements depend on the supplied reference dimensions, while assumption-based measurements are estimates rather than verified dimensions.", styles["BodyText"]), Spacer(1, 8), Paragraph("Material coverage, coats and wastage are configurable assumptions. Material and labour rates are editable project estimate inputs unless independently verified and are not supplier quotations. Generated renovation images are conceptual previews. This report is an advisory estimate, not a contractor quotation, structural engineering document, or certified construction specification.", styles["BodyText"]), Spacer(1, 12), Paragraph("Methodology", styles["Heading2"]), Paragraph("M1–M5 measurements provide the authoritative component geometry. M6 saved quantities provide purchase quantities. M7 applies the saved material and labour rates to those quantities. This PDF presents the same persisted values and does not independently recalculate material quantities.", styles["BodyText"])]

    def footer(canvas: Any, document: Any) -> None:
        canvas.saveState(); canvas.setFont("Helvetica", 8); canvas.setFillColor(colors.HexColor("#71807D")); canvas.drawString(18 * mm, 9 * mm, project.name); canvas.drawRightString(192 * mm, 9 * mm, f"Page {document.page}"); canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


@router.get("/projects/{project_id}/report")
def download_report(project_id: str, session: Session = Depends(get_db)) -> StreamingResponse:
    data = build_report(session, project_id)
    return StreamingResponse(BytesIO(data), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="renovation-report-{project_id}.pdf"'})
