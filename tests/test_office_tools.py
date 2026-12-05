"""Unit and integration tests for Office document write/update tools."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

from team_brain_mcp import office_tools, server


def test_write_and_update_docx(tmp_path: Path) -> None:
    out_docx = tmp_path / "tech_plan.docx"
    res = office_tools.write_docx(
        file_path=str(out_docx),
        title="Phương án Kỹ thuật Test",
        sections=[
            {
                "heading": "1. Tổng quan",
                "level": 1,
                "paragraphs": ["Phạm vi áp dụng cho {{MODULE_NAME}}."],
                "bullets": ["Chuẩn hóa bảng b30", "Kiểm tra Partition Pruning"],
                "table": {
                    "headers": ["Thành phần", "Trạng thái"],
                    "rows": [["{{MODULE_NAME}}", "Mới"]],
                },
                "code": "SELECT * FROM dbo.orders_fact WHERE branchcode = 'A01';",
            }
        ],
    )
    assert res["status"] == "ok"
    assert out_docx.is_file()

    # Overwrite=False must raise FileExistsError
    with pytest.raises(FileExistsError):
        office_tools.write_docx(str(out_docx), "Dup", [], overwrite=False)

    # Bold a run manually to verify style preservation on update_docx
    doc_before = Document(str(out_docx))
    doc_before.paragraphs[2].runs[0].bold = True
    doc_before.save(str(out_docx))

    upd = office_tools.update_docx(
        file_path=str(out_docx),
        replacements={"{{MODULE_NAME}}": "CORE_MODULE"},
        append_sections=[{"heading": "2. Kết luận", "level": 1, "paragraphs": ["Hoàn tất."]}],
    )
    assert upd["replacements_applied"] == 2
    assert upd["sections_appended"] == 1

    doc_after = Document(str(out_docx))
    assert any("CORE_MODULE" in p.text for p in doc_after.paragraphs)
    assert doc_after.paragraphs[2].runs[0].bold is True
    assert doc_after.tables[0].rows[1].cells[0].text == "CORE_MODULE"
    assert any("2. Kết luận" in p.text for p in doc_after.paragraphs)


def test_write_and_update_xlsx_preserves_formulas(tmp_path: Path) -> None:
    out_xlsx = tmp_path / "test_matrix.xlsx"
    res = office_tools.write_xlsx(
        file_path=str(out_xlsx),
        sheets=[
            {
                "name": "TestCases",
                "headers": ["Mã TC", "Số lượng", "Ghi chú"],
                "rows": [
                    ["TC01", 10, "Hợp lệ"],
                    ["TC02", 25, "Biên"],
                    ["Tổng", "=SUM(B2:B3)", "Công thức gốc"],
                ],
            },
            {
                "name": "Summary",
                "headers": ["Chỉ tiêu", "Giá trị"],
                "rows": [["Số case", 2]],
            },
        ],
    )
    assert res["status"] == "ok"
    assert res["sheets"] == ["TestCases", "Summary"]

    upd = office_tools.update_xlsx(
        file_path=str(out_xlsx),
        sheet_name="TestCases",
        cell_updates={"B2": 15},
        append_rows=[["TC03", 5, "Bổ sung"]],
    )
    assert upd["cells_updated"] == 1
    assert upd["rows_appended"] == 1

    wb = load_workbook(str(out_xlsx), data_only=False)
    ws = wb["TestCases"]
    assert ws["B2"].value == 15
    assert ws["B4"].value == "=SUM(B2:B3)"
    assert ws["A5"].value == "TC03"


def test_write_pptx(tmp_path: Path) -> None:
    out_pptx = tmp_path / "review_deck.pptx"
    res = office_tools.write_pptx(
        file_path=str(out_pptx),
        title="Báo cáo Kỹ thuật Hệ thống",
        subtitle="Team Phát triển Sản phẩm",
        slides=[
            {
                "title": "Kiến trúc Partition",
                "bullets": ["Cấp 1: LIST (branchcode)", "Cấp 2: RANGE (docdate)"],
                "notes": "Nhấn mạnh Partition Pruning.",
            },
            {
                "title": "Tổng hợp Bảng",
                "table": {
                    "headers": ["Tiền tố", "Mục đích"],
                    "rows": [["b20*", "Danh mục"], ["b30*", "Chứng từ"]],
                },
            },
        ],
    )
    assert res["status"] == "ok"
    assert res["slides_count"] == 3

    prs = Presentation(str(out_pptx))
    assert len(prs.slides) == 3
    assert "Báo cáo Kỹ thuật" in prs.slides[0].shapes.title.text
    assert "Partition Pruning" in prs.slides[1].notes_slide.notes_text_frame.text


def test_office_allowed_roots_sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    allowed_dir = tmp_path / "allowed"
    forbidden_dir = tmp_path / "forbidden"
    allowed_dir.mkdir()
    forbidden_dir.mkdir()

    monkeypatch.setenv("OFFICE_ALLOWED_ROOTS", str(allowed_dir))

    with pytest.raises(PermissionError):
        office_tools.write_docx(str(forbidden_dir / "bad.docx"), "Bad", [])

    ok_res = office_tools.write_docx(str(allowed_dir / "good.docx"), "Good", [])
    assert ok_res["status"] == "ok"


def test_server_exposes_all_11_tools_and_office_roundtrip(tmp_path: Path) -> None:
    # Verify MCP tool registration includes all 6 knowledge + 5 office write tools.
    tool_names = set(server.mcp._tool_manager._tools.keys())
    expected = {
        "list_catalog",
        "search_knowledge",
        "get_chunk",
        "search_code_examples",
        "get_related",
        "read_document",
        "write_docx",
        "update_docx",
        "write_xlsx",
        "update_xlsx",
        "write_pptx",
    }
    assert expected.issubset(tool_names)

    docx_path = tmp_path / "via_mcp.docx"
    res = json.loads(
        server.write_docx(
            file_path=str(docx_path),
            title="MCP Output",
            sections=[{"heading": "Mục 1", "paragraphs": ["OK"]}],
        )
    )
    assert res["status"] == "ok"
    assert docx_path.is_file()

    # Error handling returns structured JSON instead of crashing.
    err = json.loads(server.write_docx(file_path=str(docx_path), title="Dup", sections=[]))
    assert err["status"] == "error"
    assert err["error_type"] == "FileExistsError"
