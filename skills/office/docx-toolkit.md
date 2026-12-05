---
title: "Skill: Xử lý Tài liệu Word (.docx) An toàn"
summary: "Đọc outline, tìm kiếm từ khóa, trích xuất bảng/đoạn văn theo đúng thứ tự đọc và chỉnh sửa file Technical Plan / đặc tả BA .docx bằng python-docx mà vẫn giữ nguyên font/style."
tags: [skill, office, docx, python-docx, documentation]
related_to: [excel-toolkit]
---

# Skill: DOCX Toolkit (Đọc, Tìm kiếm & Chỉnh sửa `.docx`)

Dùng `python-docx` (`import docx`) để đọc và chỉnh sửa tài liệu Word (Technical Plan, đặc tả BA, biên bản họp). Không dump XML thô khi `python-docx` xử lý được sạch sẽ.

## 1. Đọc & Tìm kiếm nhanh `.docx`
- Duyệt theo thứ tự tài liệu thực tế (`doc.element.body`) để giữ đúng xen kẽ giữa **đoạn văn (`w:p`)** và **bảng (`w:tbl`)**.
- Với file lớn: đọc trước các đoạn mang style `Heading*` (outline) và đếm số bảng, hoặc tìm kiếm theo từ khóa kèm ngữ cảnh ±2 đoạn trước khi trích xuất chi tiết.

## 2. Quy tắc Chỉnh sửa `.docx` Giữ nguyên Định dạng
1. **Bảo toàn style khi thay thế chữ:** Không gán trực tiếp `paragraph.text = "..."` vì sẽ làm mất font, cỡ chữ, in đậm/nghiêng. Hãy sửa từng `run.text` trong `paragraph.runs` (nếu một cụm từ bị tách qua nhiều run, gán nội dung mới vào `runs[0].text` và đặt `""` cho các run còn lại).
2. **Sửa bảng cẩn thận:** Duyệt `doc.tables`, thao tác trên `cell.paragraphs` và giữ nguyên cấu trúc ô gộp (`merged cells`).
3. **Encoding:** Luôn xuất/xử lý chuỗi ở UTF-8 để giữ nguyên dấu tiếng Việt.

## 3. Dùng trực tiếp MCP Tool của `team-brain-mcp`
- Tạo mới tài liệu Word (Technical Plan, biên bản): gọi tool `write_docx(file_path, title, sections, overwrite)`.
- Cập nhật thay thế placeholder hoặc nối thêm mục mới bảo toàn định dạng: gọi tool `update_docx(file_path, replacements, append_sections)`.
