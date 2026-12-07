import io
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, Polygon as MplPolygon
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as RLImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from shapely.geometry import shape
from sqlalchemy.orm import Session

from app.config import ROOT_DIR, get_settings
from app.models.models import City, Report, Ward
from app.services.ai_analyst import generate_structured_recommendations
from app.services.analytics import (
    analyze_vegetation_temperature_relationship,
    classify_heat_category,
    compare_wards,
    get_city_dashboard,
    get_temperature_history,
    get_vegetation_statistics,
    get_ward_statistics,
)
from app.services.hotspot import identify_hotspots

REPORTS_DIR = ROOT_DIR / "backend" / "generated_reports"


def _lst_hex_color(avg_lst: Optional[float], thresholds: dict[str, float]) -> str:
    if avg_lst is None:
        return "#cbd5e1"
    if avg_lst >= thresholds["extreme"]:
        return "#dc2626"
    if avg_lst >= thresholds["hot"]:
        return "#f97316"
    if avg_lst >= thresholds["moderate"]:
        return "#eab308"
    return "#10b981"


def _render_ward_map_png(
    wards: list[Ward],
    ward_stats_map: dict[int, dict[str, Any]],
    selected_ids: set[int],
    thresholds: dict[str, float],
    city_name: str,
) -> Optional[io.BytesIO]:
    polygons_exist = any(w.ward_boundary is not None for w in wards)
    if not polygons_exist:
        return None

    fig, ax = plt.subplots(figsize=(6.8, 4.2), dpi=160)
    minx, miny, maxx, maxy = 180.0, 90.0, -180.0, -90.0

    for w in wards:
        if not w.ward_boundary:
            continue
        geom = shape(w.ward_boundary)
        bx0, by0, bx1, by1 = geom.bounds
        minx, miny = min(minx, bx0), min(miny, by0)
        maxx, maxy = max(maxx, bx1), max(maxy, by1)

        ws = ward_stats_map.get(w.ward_id)
        avg_lst = ws.get("latest_average_lst") if ws else None
        fill = _lst_hex_color(avg_lst, thresholds)
        is_selected = w.ward_id in selected_ids
        edge_color = "#0f172a" if is_selected else "#ffffff"
        lw = 2.0 if is_selected else 1.0
        alpha = 0.88 if is_selected else 0.45

        geoms = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
        for poly in geoms:
            coords = list(poly.exterior.coords)
            patch = MplPolygon(
                coords,
                closed=True,
                facecolor=fill,
                edgecolor=edge_color,
                linewidth=lw,
                alpha=alpha,
            )
            ax.add_patch(patch)

        show_labels = len(wards) <= 30 or (len(selected_ids) <= 12 and is_selected and len(selected_ids) < len(wards))
        if show_labels:
            c = geom.centroid
            label = w.ward_code or w.ward_name[:10]
            if avg_lst is not None:
                label = f"{label}\n{avg_lst:.1f}°C"
            ax.text(
                c.x,
                c.y,
                label,
                ha="center",
                va="center",
                fontsize=6.5,
                fontweight="bold" if is_selected else "normal",
                color="#0f172a",
            )

    pad_x = max(0.005, (maxx - minx) * 0.08)
    pad_y = max(0.005, (maxy - miny) * 0.08)
    ax.set_xlim(minx - pad_x, maxx + pad_x)
    ax.set_ylim(miny - pad_y, maxy + pad_y)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title(f"{city_name} – Ward Surface Temperature (LST) Map", fontsize=10, fontweight="bold")
    ax.set_xlabel("Longitude", fontsize=8)
    ax.set_ylabel("Latitude", fontsize=8)
    ax.tick_params(labelsize=7)

    legend_handles = [
        Patch(facecolor="#10b981", label=f"Cool (<{thresholds['moderate']:.0f}°C)"),
        Patch(facecolor="#eab308", label=f"Warm ({thresholds['moderate']:.0f}-{thresholds['hot']:.0f}°C)"),
        Patch(facecolor="#f97316", label=f"Hot ({thresholds['hot']:.0f}-{thresholds['extreme']:.0f}°C)"),
        Patch(facecolor="#dc2626", label=f"Extremely Hot (>={thresholds['extreme']:.0f}°C)"),
    ]
    ax.legend(handles=legend_handles, loc="upper right", fontsize=6.5, frameon=True)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160)
    plt.close(fig)
    buf.seek(0)
    return buf


def _render_ward_comparison_chart_png(ward_rows: list[dict[str, Any]]) -> Optional[io.BytesIO]:
    with_data = [w for w in ward_rows if w.get("latest_average_lst") is not None]
    if not with_data:
        return None

    sorted_rows = sorted(with_data, key=lambda x: x["latest_average_lst"], reverse=True)[:12]
    names = [w["ward_name"][:16] for w in sorted_rows]
    lst_vals = [w["latest_average_lst"] for w in sorted_rows]
    veg_vals = [w["latest_vegetation_percentage"] for w in sorted_rows]

    fig, ax1 = plt.subplots(figsize=(6.8, 3.6), dpi=160)
    x = range(len(names))
    bars = ax1.bar([i - 0.18 for i in x], lst_vals, width=0.36, color="#f97316", label="Mean LST (°C)")
    ax1.set_ylabel("Mean LST (°C)", fontsize=8, color="#c2410c")
    ax1.tick_params(axis="y", labelsize=7)
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(names, rotation=32, ha="right", fontsize=7)

    ax2 = ax1.twinx()
    ax2.bar([i + 0.18 for i in x], veg_vals, width=0.36, color="#10b981", label="Vegetation (%)")
    ax2.set_ylabel("Vegetation (%)", fontsize=8, color="#047857")
    ax2.tick_params(axis="y", labelsize=7)

    ax1.set_title("Ward Mean Surface Temperature vs. Vegetation Coverage", fontsize=10, fontweight="bold")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=7)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160)
    plt.close(fig)
    buf.seek(0)
    return buf


def _render_history_chart_png(monthly_series: list[dict[str, Any]]) -> Optional[io.BytesIO]:
    if not monthly_series:
        return None
    periods = [p["period"] for p in monthly_series]
    avg_lst = [p["average_lst"] for p in monthly_series]
    max_lst = [p["maximum_lst"] for p in monthly_series]
    min_lst = [p["minimum_lst"] for p in monthly_series]

    fig, ax = plt.subplots(figsize=(6.8, 3.2), dpi=160)
    ax.plot(periods, max_lst, color="#dc2626", linewidth=1.4, linestyle="--", label="Max LST (°C)")
    ax.plot(periods, avg_lst, color="#f97316", linewidth=2.2, marker="o", markersize=3.5, label="Mean LST (°C)")
    ax.plot(periods, min_lst, color="#0284c7", linewidth=1.4, linestyle=":", label="Min LST (°C)")
    ax.set_title("Historical Monthly Land Surface Temperature Trajectory", fontsize=10, fontweight="bold")
    ax.set_ylabel("LST (°C)", fontsize=8)
    ax.tick_params(axis="x", rotation=35, labelsize=7)
    ax.tick_params(axis="y", labelsize=7)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(fontsize=7, loc="best")
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160)
    plt.close(fig)
    buf.seek(0)
    return buf


def _make_table(rows: list[list[str]], col_widths: Optional[list[float]] = None) -> Table:
    styles = getSampleStyleSheet()
    header_style = ParagraphStyle(
        "UHTableHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.white,
    )
    cell_style = ParagraphStyle(
        "UHTableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10.5,
        textColor=colors.HexColor("#1e293b"),
        wordWrap="CJK",
    )
    wrapped_rows: list[list[Any]] = []
    for row_idx, row in enumerate(rows):
        st = header_style if row_idx == 0 else cell_style
        wrapped_rows.append([Paragraph(str(cell), st) for cell in row])

    tbl = Table(wrapped_rows, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def generate_pdf_report(
    db: Session,
    city: City,
    report_type: str = "city",
    ward_ids: Optional[list[int]] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    custom_title: Optional[str] = None,
    include_ai_narrative: bool = False,
) -> Report:
    """Compile all 10 environmental report sections + charts/map into a downloadable PDF file."""
    cfg = get_settings()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    all_wards = db.query(Ward).filter(Ward.city_id == city.city_id).order_by(Ward.ward_name.asc()).all()
    if ward_ids:
        target_wards = [w for w in all_wards if w.ward_id in set(ward_ids)]
    else:
        target_wards = all_wards
    if not target_wards:
        raise ValueError("No matching wards found for report generation.")

    target_ids = [w.ward_id for w in target_wards]
    dashboard = get_city_dashboard(db, city=city, start_date=start_date, end_date=end_date)
    ward_stats_all = get_ward_statistics(db, city_id=city.city_id, start_date=start_date, end_date=end_date)
    ward_stats_map = {w["ward_id"]: w for w in ward_stats_all.get("wards", [])}
    selected_stats = [ward_stats_map[wid] for wid in target_ids if wid in ward_stats_map]

    hotspots = identify_hotspots(db, city_id=city.city_id)
    veg_stats = get_vegetation_statistics(db, city_id=city.city_id, start_date=start_date, end_date=end_date)
    veg_corr = analyze_vegetation_temperature_relationship(
        db, city_id=city.city_id, start_date=start_date, end_date=end_date
    )
    history = get_temperature_history(
        db,
        city_id=city.city_id,
        ward_ids=target_ids if ward_ids else None,
        start_date=start_date,
        end_date=end_date,
    )
    comparison = (
        compare_wards(db, ward_ids=target_ids, start_date=start_date, end_date=end_date)
        if len(target_ids) >= 2
        else None
    )
    ai_bundle = generate_structured_recommendations(
        db,
        city_id=city.city_id,
        ward_id=target_ids[0] if len(target_ids) == 1 else None,
        include_llm_narrative=include_ai_narrative,
    )

    title = custom_title or (
        f"UrbanHeat Environmental Report – {city.city_name}"
        if not ward_ids
        else f"UrbanHeat Ward Report – {', '.join(w.ward_name for w in target_wards[:3])}"
    )

    filename = f"urbanheat_report_{city.city_id}_{uuid.uuid4().hex[:10]}.pdf"
    pdf_path = REPORTS_DIR / filename

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "UHTitle",
        parent=styles["Heading1"],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "UHH2",
        parent=styles["Heading2"],
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#047857"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "UHBody",
        parent=styles["BodyText"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=5,
    )
    note_style = ParagraphStyle(
        "UHNote",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#475569"),
        backColor=colors.HexColor("#f1f5f9"),
        borderPadding=6,
        spaceAfter=6,
    )

    story: list[Any] = []

    # Cover Header
    story.append(Paragraph(escape(title), title_style))
    story.append(
        Paragraph(
            escape(
                f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | "
                f"{city.city_name}, {city.state}, {city.country}"
            ),
            note_style,
        )
    )

    # 1. Executive Summary
    story.append(Paragraph("1. Executive Summary", h2_style))
    if dashboard.has_data:
        for line in dashboard.environmental_insights:
            story.append(Paragraph(f"• {escape(line)}", body_style))
    else:
        story.append(
            Paragraph("No environmental observations exist for the selected filters.", body_style)
        )

    # 2. City and Ward Details
    story.append(Paragraph("2. City and Ward Details", h2_style))
    story.append(
        Paragraph(
            escape(
                f"City: {city.city_name}, {city.state}, {city.country}. "
                f"Wards included in this report: {len(target_wards)} of {len(all_wards)} registered city wards. "
                f"Period filter: {start_date.isoformat() if start_date else 'Earliest'} to "
                f"{end_date.isoformat() if end_date else 'Latest'}."
            ),
            body_style,
        )
    )
    display_wards = target_wards[:25]
    ward_detail_rows = [["Ward Code", "Ward Name", "Land Use", "Area (km²)", "Pop. Density"]]
    for w in display_wards:
        ward_detail_rows.append(
            [
                escape(w.ward_code or "—"),
                escape(w.ward_name),
                escape(w.land_use_type or "—"),
                f"{w.area_sq_km:.2f}" if w.area_sq_km else "—",
                f"{w.population_density:,.0f}" if w.population_density else "—",
            ]
        )
    story.append(_make_table(ward_detail_rows, [0.8 * inch, 1.8 * inch, 2.0 * inch, 0.9 * inch, 1.0 * inch]))
    if len(target_wards) > 25:
        story.append(
            Paragraph(
                escape(f"Note: Showing first 25 of {len(target_wards)} wards in this summary table."),
                note_style,
            )
        )
    story.append(Spacer(1, 8))

    # Embedded Map
    thresholds = {
        "moderate": cfg.hotspot_moderate_threshold,
        "hot": cfg.hotspot_high_threshold,
        "extreme": cfg.hotspot_extreme_threshold,
    }
    map_buf = _render_ward_map_png(
        wards=all_wards,
        ward_stats_map=ward_stats_map,
        selected_ids=set(target_ids),
        thresholds=thresholds,
        city_name=city.city_name,
    )
    if map_buf is not None:
        story.append(RLImage(map_buf, width=6.4 * inch, height=3.95 * inch))
        story.append(Spacer(1, 6))

    # 3. Temperature Statistics
    story.append(Paragraph("3. Temperature Statistics (Land Surface Temperature)", h2_style))
    sorted_stats = sorted(
        selected_stats,
        key=lambda ws: (ws.get("latest_average_lst") is not None, ws.get("latest_average_lst") or 0.0),
        reverse=True,
    )
    display_stats = sorted_stats[:25]
    temp_rows = [["Ward", "Latest Date", "Mean LST", "Max LST", "Min LST", "Category"]]
    for ws in display_stats:
        if ws.get("observation_count", 0) == 0:
            temp_rows.append([escape(ws["ward_name"]), "—", "—", "—", "—", "No Data"])
        else:
            temp_rows.append(
                [
                    escape(ws["ward_name"]),
                    escape(ws["latest_observation_date"]),
                    f"{ws['latest_average_lst']:.2f}°C",
                    f"{ws['latest_maximum_lst']:.2f}°C",
                    f"{ws['latest_minimum_lst']:.2f}°C",
                    escape(ws["heat_category"]),
                ]
            )
    story.append(_make_table(temp_rows, [1.8 * inch, 0.95 * inch, 0.85 * inch, 0.85 * inch, 0.85 * inch, 1.2 * inch]))
    if len(sorted_stats) > 25:
        story.append(
            Paragraph(
                escape(f"Note: Showing top 25 warmest wards of {len(sorted_stats)} evaluated wards."),
                note_style,
            )
        )
    story.append(Spacer(1, 6))

    # 4. Vegetation Analysis
    story.append(Paragraph("4. Vegetation & NDVI Analysis", h2_style))
    if "error" not in veg_corr:
        story.append(Paragraph(escape(veg_corr["interpretation"]), body_style))
    if "error" not in veg_stats:
        story.append(
            Paragraph(
                escape(
                    f"City-wide mean vegetation coverage: {veg_stats['mean_vegetation_percentage']:.2f}% "
                    f"(mean NDVI: {veg_stats['mean_ndvi']:.3f}). "
                    f"Wards below {veg_stats['insufficient_threshold_pct']:.0f}% threshold: "
                    f"{veg_stats['insufficient_vegetation_count']}."
                ),
                body_style,
            )
        )
    comp_chart_buf = _render_ward_comparison_chart_png(selected_stats)
    if comp_chart_buf is not None:
        story.append(RLImage(comp_chart_buf, width=6.4 * inch, height=3.4 * inch))

    story.append(PageBreak())

    # 5. Heat Hotspot Identification
    story.append(Paragraph("5. Heat Hotspot Identification & Prioritization", h2_style))
    story.append(Paragraph(escape(hotspots.get("scientific_caveat", "")), note_style))
    hs_list = [h for h in hotspots.get("all_wards_ranked", []) if h["ward_id"] in set(target_ids)]
    display_hs = hs_list[:20]
    hs_rows = [["Rank", "Ward", "Mean LST", "Veg %", "Priority", "Flagged Reason"]]
    for h in display_hs:
        hs_rows.append(
            [
                f"#{h['temperature_rank']}",
                escape(h["ward_name"]),
                f"{h['average_lst']:.2f}°C",
                f"{h['vegetation_percentage']:.1f}%",
                f"{h['priority_score']:.1f}",
                escape(h["reasons"][0] if h["reasons"] else "—"),
            ]
        )
    story.append(_make_table(hs_rows, [0.45 * inch, 1.45 * inch, 0.75 * inch, 0.6 * inch, 0.65 * inch, 2.6 * inch]))
    if len(hs_list) > 20:
        story.append(
            Paragraph(
                escape(f"Note: Showing top 20 priority wards of {len(hs_list)} ranked wards."),
                note_style,
            )
        )
    story.append(Spacer(1, 8))

    # 6. Historical Trends
    story.append(Paragraph("6. Historical Trends", h2_style))
    if history.get("has_data"):
        story.append(
            Paragraph(
                escape(
                    f"Observed across {history.get('total_observations', 0)} ward record(s) from "
                    f"{history.get('earliest_observation_date', '—')} to {history.get('latest_observation_date', '—')}."
                ),
                body_style,
            )
        )
        hist_buf = _render_history_chart_png(history.get("monthly_series", []))
        if hist_buf is not None:
            story.append(RLImage(hist_buf, width=6.4 * inch, height=3.0 * inch))
    else:
        story.append(Paragraph("No historical records available for the selected scope.", body_style))

    # 7. Ward Comparisons
    story.append(Paragraph("7. Ward-to-Ward Comparisons", h2_style))
    if comparison and comparison.get("comparison_summary"):
        cs = comparison["comparison_summary"]
        story.append(
            Paragraph(
                escape(
                    f"Across {comparison['compared_count']} compared wards, {cs['hottest_ward']} "
                    f"({cs['hottest_latest_lst']:.2f}°C) is {cs['temperature_difference_celsius']:.2f}°C warmer "
                    f"than {cs['coolest_ward']} ({cs['coolest_latest_lst']:.2f}°C), corresponding with a "
                    f"{cs['vegetation_gap_pct']:.1f}% vegetation coverage gap between "
                    f"{cs['highest_vegetation_ward']} ({cs['highest_vegetation_pct']:.1f}%) and "
                    f"{cs['lowest_vegetation_ward']} ({cs['lowest_vegetation_pct']:.1f}%)."
                ),
                body_style,
            )
        )
    else:
        story.append(
            Paragraph("Single-ward scope selected; select 2+ wards to view multi-ward thermal deltas.", body_style)
        )

    # 8. AI-Generated Insights
    story.append(Paragraph("8. AI-Generated Analytical Insights", h2_style))
    if ai_bundle.get("ai_narrative"):
        for para in str(ai_bundle["ai_narrative"]).split("\n\n"):
            if para.strip():
                story.append(Paragraph(escape(para.strip()), body_style))
    else:
        hs_sum = ai_bundle.get("hotspots_summary") or {}
        if hs_sum.get("city_mean_lst") is not None:
            top_names = ", ".join(hs_sum.get("top_hotspots") or []) or "None"
            story.append(
                Paragraph(
                    escape(
                        f"Analytical synthesis: City-wide mean surface temperature is {hs_sum['city_mean_lst']:.2f}°C "
                        f"with {hs_sum.get('hotspot_count', 0)} hotspot ward(s) exceeding threshold (highest priority: {top_names})."
                    ),
                    body_style,
                )
            )
        if ai_bundle.get("vegetation_correlation"):
            story.append(Paragraph(escape(ai_bundle["vegetation_correlation"]), body_style))

    # 9. Mitigation Recommendations
    story.append(Paragraph("9. Tailored Heat Mitigation Recommendations", h2_style))
    rec_rows = [["Ward", "Priority", "Evidence", "Suggested Mitigation Action"]]
    for rec in ai_bundle.get("recommendations", []):
        rec_rows.append(
            [
                escape(rec["ward_name"]),
                escape(rec["priority_level"]),
                escape(rec["supporting_evidence"]),
                escape(f"{rec['suggested_action']} Expected benefit: {rec['expected_benefit']}"),
            ]
        )
    if len(rec_rows) > 1:
        story.append(_make_table(rec_rows, [1.3 * inch, 0.75 * inch, 1.55 * inch, 2.9 * inch]))
    else:
        story.append(Paragraph("No recommendations generated (insufficient ward metrics).", body_style))

    # 10. Data Sources and Limitations
    story.append(Paragraph("10. Data Sources & Scientific Limitations", h2_style))
    sources_text = ", ".join(dashboard.data_provenance) if dashboard.data_provenance else "None"
    limitations = [
        f"Data sources represented: {sources_text}.",
        "Demonstration provenance: Synthetic data is explicitly flagged and does not reflect real-world measured city observations."
        if city.is_demonstration
        else "Uploaded dataset provenance: Accuracy depends on uploaded GeoJSON geometry and CSV sensor quality.",
        "Thermal vs. optical sensors: Landsat 8/9 and MODIS provide thermal LST; Sentinel-2 provides optical NDVI/vegetation only and does not directly measure thermal LST.",
        "Surface temperature caveat: Satellite LST reflects surface skin temperature of roofs/pavements/canopy and cannot be used alone to diagnose human ambient heat exposure.",
    ]
    for lim in limitations:
        story.append(Paragraph(f"• {escape(lim)}", body_style))

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        rightMargin=0.6 * inch,
        leftMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title=title,
        author="UrbanHeat Environmental Intelligence",
    )
    doc.build(story)

    report = Report(
        city_id=city.city_id,
        report_type=report_type,
        title=title,
        parameters={
            "ward_ids": target_ids,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        report_location=str(pdf_path),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
