"""Office document creation and update helpers (.docx, .xlsx, .pptx) with path sandboxing."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from docx import Document
from docx.shared import Pt
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.util import Inches, Pt as PptxPt


def _get_allowed_roots() -> list[Path]:
    """Return allowed output root directories from OFFICE_ALLOWED_ROOTS if configured."""
    raw = os.environ.get("OFFICE_ALLOWED_ROOTS", "").strip()
    if not raw:
        return []
    roots: list[Path] = []
    for part in raw.split(os.pathsep):
        cleaned = part.strip()
        if cleaned:
            roots.append(Path(cleaned).expanduser().resolve())
    return roots


def _validate_output_path(
    file_path: str,
    expected_ext: str,
    *,
    must_exist: bool = False,
    overwrite: bool = False,
) -> Path:
    """Validate file extension, optional OFFICE_ALLOWED_ROOTS sandbox, and existence rules."""
    if not file_path or not file_path.strip():
        raise ValueError("file_path must not be empty.")

    target = Path(file_path).expanduser().resolve()
    if target.suffix.lower() != expected_ext.lower():
        raise ValueError(f"Expected a '{expected_ext}' file path, got '{target.name}'.")

    allowed_roots = _get_allowed_roots()
    if allowed_roots and not any(target.is_relative_to(root) for root in allowed_roots):
        roots_display = ", ".join(str(r) for r in allowed_roots)
        raise PermissionError(
            f"Target path '{target}' is outside OFFICE_ALLOWED_ROOTS ({roots_display})."
        )

    if must_exist:
        if not target.is_file():
            raise FileNotFoundError(f"Target file does not exist: '{target}'.")
    else:
        if target.exists() and not overwrite:
            raise FileExistsError(
                f"Target file already exists: '{target}'. Pass overwrite=True to replace it."
            )
        target.parent.mkdir(parents=True, exist_ok=True)

    return target


def _append_docx_sections(doc: Document, sections: list[dict[str, Any]]) -> None:
    """Append structured sections (headings, paragraphs, bullets, tables, code) to a Document."""
    for sec in sections:
        heading = sec.get("heading")
        if heading:
            level = int(sec.get("level", 1))
            level = max(1, min(level, 4))
            doc.add_heading(str(heading), level=level)

        for para_text in sec.get("paragraphs") or []:
            doc.add_paragraph(str(para_text))

        for bullet_text in sec.get("bullets") or []:
            doc.add_paragraph(str(bullet_text), style="List Bullet")

        table_spec = sec.get("table")
        if isinstance(table_spec, dict):
            headers = [str(h) for h in (table_spec.get("headers") or [])]
            rows = table_spec.get("rows") or []
            col_count = len(headers) or (max((len(r) for r in rows), default=0))
            if col_count > 0:
                total_rows = len(rows) + (1 if headers else 0)
                tbl = doc.add_table(rows=total_rows, cols=col_count)
                tbl.style = "Table Grid"
                row_offset = 0
                if headers:
                    hdr_cells = tbl.rows[0].cells
                    for c_idx, hdr_text in enumerate(headers):
                        hdr_cells[c_idx].text = hdr_text
                        for p in hdr_cells[c_idx].paragraphs:
                            for run in p.runs:
                                run.bold = True
                    row_offset = 1
                for r_idx, row_vals in enumerate(rows):
                    row_cells = tbl.rows[r_idx + row_offset].cells
                    for c_idx in range(min(col_count, len(row_vals))):
                        row_cells[c_idx].text = "" if row_vals[c_idx] is None else str(row_vals[c_idx])

        code_text = sec.get("code")
        if code_text:
            code_para = doc.add_paragraph()
            run = code_para.add_run(str(code_text))
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)


def write_docx(
    file_path: str,
    title: str,
    sections: list[dict[str, Any]],
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create a formatted Word (.docx) document with UTF-8 Vietnamese support."""
    target = _validate_output_path(file_path, ".docx", must_exist=False, overwrite=overwrite)
    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(11)

    if title:
        doc.add_heading(str(title), level=0)

    _append_docx_sections(doc, sections)
    doc.save(str(target))
    return {
        "status": "ok",
        "file_path": str(target),
        "sections_written": len(sections),
        "tables_count": len(doc.tables),
    }


def _replace_in_paragraph(paragraph: Any, replacements: dict[str, str]) -> int:
    """Replace placeholders inside a docx paragraph while preserving run formatting."""
    if not paragraph.runs:
        return 0

    count = 0
    for old_text, new_text in replacements.items():
        if not old_text:
            continue
        while old_text in paragraph.text:
            replaced_in_single_run = False
            for run in paragraph.runs:
                if old_text in run.text:
                    run.text = run.text.replace(old_text, new_text, 1)
                    replaced_in_single_run = True
                    count += 1
                    break
            if not replaced_in_single_run:
                # Placeholder spans multiple runs: keep first run's styling and clear remaining runs.
                full_text = paragraph.text.replace(old_text, new_text, 1)
                paragraph.runs[0].text = full_text
                for run in paragraph.runs[1:]:
                    run.text = ""
                count += 1
    return count


def update_docx(
    file_path: str,
    replacements: dict[str, str] | None = None,
    append_sections: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Update an existing .docx file via style-preserving replacements and/or appended sections."""
    target = _validate_output_path(file_path, ".docx", must_exist=True)
    doc = Document(str(target))

    replaced_count = 0
    if replacements:
        for para in doc.paragraphs:
            replaced_count += _replace_in_paragraph(para, replacements)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        replaced_count += _replace_in_paragraph(para, replacements)

    appended_count = 0
    if append_sections:
        _append_docx_sections(doc, append_sections)
        appended_count = len(append_sections)

    doc.save(str(target))
    return {
        "status": "ok",
        "file_path": str(target),
        "replacements_applied": replaced_count,
        "sections_appended": appended_count,
    }


def _populate_xlsx_sheet(ws: Any, headers: list[Any], rows: list[list[Any]]) -> None:
    """Write headers and rows to an openpyxl worksheet with clean table styling."""
    header_fill = PatternFill(fill_type="solid", start_color="D9E1F2", end_color="D9E1F2")
    header_font = Font(name="Calibri", size=11, bold=True)
    body_font = Font(name="Calibri", size=11)
    thin_side = Side(style="thin", color="BFBFBF")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    row_cursor = 1
    if headers:
        for c_idx, val in enumerate(headers, start=1):
            cell = ws.cell(row=row_cursor, column=c_idx, value=val)
            cell.fill = header_fill
            cell.font = header_font
            cell.border = cell_border
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        row_cursor += 1

    for row_vals in rows:
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=row_cursor, column=c_idx, value=val)
            cell.font = body_font
            cell.border = cell_border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row_cursor += 1

    for col_idx in range(1, ws.max_column + 1):
        max_len = 0
        col_letter = get_column_letter(col_idx)
        for r_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=r_idx, column=col_idx).value
            if val is not None:
                text = str(val)
                longest_line = max((len(line) for line in text.splitlines()), default=0)
                max_len = max(max_len, longest_line)
        ws.column_dimensions[col_letter].width = max(12, min(max_len + 4, 60))


def write_xlsx(
    file_path: str,
    sheets: list[dict[str, Any]],
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create an Excel (.xlsx) workbook with styled headers, auto-fit widths, and formula support."""
    if not sheets:
        raise ValueError("sheets must contain at least one sheet definition.")

    target = _validate_output_path(file_path, ".xlsx", must_exist=False, overwrite=overwrite)
    wb = Workbook()
    default_ws = wb.active

    created_names: list[str] = []
    for idx, sheet_spec in enumerate(sheets):
        raw_name = str(sheet_spec.get("name") or f"Sheet{idx + 1}").strip()[:31]
        ws = default_ws if idx == 0 else wb.create_sheet(title=raw_name)
        if idx == 0:
            ws.title = raw_name
        headers = list(sheet_spec.get("headers") or [])
        rows = [list(r) for r in (sheet_spec.get("rows") or [])]
        _populate_xlsx_sheet(ws, headers, rows)
        created_names.append(ws.title)

    wb.save(str(target))
    return {
        "status": "ok",
        "file_path": str(target),
        "sheets": created_names,
    }


def update_xlsx(
    file_path: str,
    sheet_name: str,
    cell_updates: dict[str, Any] | None = None,
    append_rows: list[list[Any]] | None = None,
    create_sheet_if_missing: bool = False,
) -> dict[str, Any]:
    """Update an existing .xlsx workbook while preserving all existing Excel formulas."""
    target = _validate_output_path(file_path, ".xlsx", must_exist=True)
    # Must open with data_only=False so existing formulas are preserved on save.
    wb = load_workbook(str(target), data_only=False)

    if sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
    elif create_sheet_if_missing:
        ws = wb.create_sheet(title=sheet_name[:31])
    else:
        raise KeyError(
            f"Sheet '{sheet_name}' not found. Available sheets: {', '.join(wb.sheetnames)}."
        )

    cells_updated = 0
    if cell_updates:
        for coord, val in cell_updates.items():
            ws[str(coord).strip().upper()].value = val
            cells_updated += 1

    rows_appended = 0
    if append_rows:
        for row_vals in append_rows:
            ws.append(list(row_vals))
            rows_appended += 1

    wb.save(str(target))
    return {
        "status": "ok",
        "file_path": str(target),
        "sheet_name": ws.title,
        "cells_updated": cells_updated,
        "rows_appended": rows_appended,
    }


def write_pptx(
    file_path: str,
    title: str,
    slides: list[dict[str, Any]],
    subtitle: str = "",
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create a 16:9 PowerPoint (.pptx) deck with title, bullet, table, and speaker-note slides."""
    target = _validate_output_path(file_path, ".pptx", must_exist=False, overwrite=overwrite)
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Slide 1: Title slide
    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    if title_slide.shapes.title:
        title_slide.shapes.title.text = str(title)
    if len(title_slide.placeholders) > 1:
        title_slide.placeholders[1].text = str(subtitle)

    for slide_spec in slides:
        bullets = [str(b) for b in (slide_spec.get("bullets") or [])]
        table_spec = slide_spec.get("table")
        has_table = isinstance(table_spec, dict) and (
            bool(table_spec.get("headers")) or bool(table_spec.get("rows"))
        )

        # Use Title and Content (layout 1) when bullets exist, Title Only (layout 5) for table-only.
        layout_idx = 1 if bullets or not has_table else 5
        slide = prs.slides.add_slide(prs.slide_layouts[layout_idx])

        slide_title = str(slide_spec.get("title") or "")
        if slide.shapes.title:
            slide.shapes.title.text = slide_title

        if bullets and len(slide.placeholders) > 1:
            tf = slide.placeholders[1].text_frame
            tf.clear()
            for b_idx, bullet_text in enumerate(bullets):
                p = tf.paragraphs[0] if b_idx == 0 else tf.add_paragraph()
                p.text = bullet_text
                p.level = 0
                p.font.size = PptxPt(18)

        if has_table:
            headers = [str(h) for h in (table_spec.get("headers") or [])]
            rows = table_spec.get("rows") or []
            col_count = len(headers) or max((len(r) for r in rows), default=0)
            row_count = len(rows) + (1 if headers else 0)
            if col_count > 0 and row_count > 0:
                top_in = 4.2 if bullets else 1.5
                height_in = min(5.3, max(1.2, 0.45 * row_count))
                tbl_shape = slide.shapes.add_table(
                    row_count,
                    col_count,
                    Inches(0.6),
                    Inches(top_in),
                    Inches(12.1),
                    Inches(height_in),
                )
                tbl = tbl_shape.table
                r_offset = 0
                if headers:
                    for c_idx, hdr_text in enumerate(headers):
                        cell = tbl.cell(0, c_idx)
                        cell.text = hdr_text
                        for p in cell.text_frame.paragraphs:
                            p.font.bold = True
                            p.font.size = PptxPt(13)
                    r_offset = 1
                for r_idx, row_vals in enumerate(rows):
                    for c_idx in range(min(col_count, len(row_vals))):
                        cell = tbl.cell(r_idx + r_offset, c_idx)
                        cell.text = "" if row_vals[c_idx] is None else str(row_vals[c_idx])
                        for p in cell.text_frame.paragraphs:
                            p.font.size = PptxPt(12)

        notes = slide_spec.get("notes")
        if notes:
            slide.notes_slide.notes_text_frame.text = str(notes)

    prs.save(str(target))
    return {
        "status": "ok",
        "file_path": str(target),
        "slides_count": len(prs.slides),
    }
