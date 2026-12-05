---
title: "Skill: Xử lý Bảng tính Excel (.xlsx) Bảo toàn Công thức"
summary: "Đọc cấu trúc sheet, xuất bảng Markdown, tìm kiếm và chỉnh sửa workbook Excel (.xlsx) bằng openpyxl mà không làm mất công thức (quy tắc data_only=False khi lưu)."
tags: [skill, office, excel, xlsx, openpyxl, testing]
related_to: [docx-toolkit]
---

# Skill: Excel Toolkit (Đọc, Tìm kiếm & Chỉnh sửa `.xlsx`)

Dùng `openpyxl` cho các file Excel (ma trận test case, bảng ánh xạ chỉ tiêu, checklist nghiệp vụ).

## 1. Quy tắc Đọc vs Ghi Bắt buộc
- **Chỉ đọc giá trị đã tính (Read-Only):** Mở bằng `openpyxl.load_workbook(path, data_only=True, read_only=True)` để lấy giá trị cached của các ô công thức.
- **Mở để chỉnh sửa & Lưu (Write):** **TUYỆT ĐỐI KHÔNG mở với `data_only=True` khi sẽ gọi `wb.save(...)`!** Nếu lưu từ workbook mở với `data_only=True`, `openpyxl` sẽ **xóa vĩnh viễn toàn bộ công thức Excel** và ghi đè thành giá trị tĩnh.
  - Luôn mở bằng mặc định `openpyxl.load_workbook(path)` (`data_only=False`) khi cần chỉnh sửa và lưu file.

## 2. Thao tác chuẩn
- **Kiểm tra tổng quan:** Liệt kê `wb.sheetnames`, kích thước (`max_row`, `max_column`) và dòng tiêu đề đầu tiên trước khi dump dữ liệu.
- **Bảo toàn style:** Khi ghi dữ liệu vào ô có sẵn định dạng, chỉ cập nhật `cell.value` và giữ nguyên `font`, `fill`, `border`, `number_format`.

## 3. Dùng trực tiếp MCP Tool của `team-brain-mcp`
- Tạo mới workbook Excel (ma trận testcase, bảng ánh xạ): gọi tool `write_xlsx(file_path, sheets, overwrite)`.
- Cập nhật ô hoặc nối dòng mới mà **giữ nguyên công thức**: gọi tool `update_xlsx(file_path, sheet_name, cell_updates, append_rows)`.
