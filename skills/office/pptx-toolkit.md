---
title: "Skill: Tạo Slide PowerPoint Kỹ thuật (.pptx)"
summary: "Hướng dẫn thiết kế và xuất bộ slide PowerPoint 16:9 trình bày phương án kỹ thuật, kiến trúc hệ thống hoặc báo cáo tổng kết bằng tool write_pptx."
tags: [skill, office, pptx, powerpoint, presentation]
keywords: [slide, thuyết trình, báo cáo powerpoint, pptx]
related_to: [docx-toolkit, excel-toolkit]
---

# Skill: PPTX Toolkit (Tạo Slide Trình bày `.pptx`)

Dùng `python-pptx` hoặc gọi trực tiếp MCP tool `write_pptx` của `team-brain-mcp` để tạo slide 16:9 sạch, dễ đọc khi họp review phương án hoặc báo cáo tiến độ.

## 1. Nguyên tắc thiết kế Slide Kỹ thuật
1. **1 Slide = 1 Thông điệp chính:** Tiêu đề slide nêu kết luận/nội dung trọng tâm (không đặt tiêu đề chung chung).
2. **Tối đa 4–5 bullet / slide:** Mỗi bullet ngắn gọn dưới 12–15 từ; phần giải thích chi tiết đưa vào **Speaker Notes (`notes`)**.
3. **Ưu tiên Bảng so sánh (`table`):** Khi trình bày danh sách component, ma trận trạng thái hoặc so sánh phương án, dùng bảng thay cho đoạn văn dài.

## 2. Gọi trực tiếp MCP Tool `write_pptx`
```json
{
  "file_path": "D:\\Outputs\\ReviewKienTruc.pptx",
  "title": "Phương án Kỹ thuật & Triển khai",
  "subtitle": "Team Phát triển Sản phẩm",
  "slides": [
    {
      "title": "1. Kiến trúc tổng thể",
      "bullets": [
        "Tách lớp dữ liệu, view và giao diện rõ ràng",
        "Đảm bảo hiệu năng truy vấn trên bảng lớn"
      ],
      "notes": "Trình bày chi tiết luồng xử lý từ UI xuống DB."
    },
    {
      "title": "2. Phân tích tác động",
      "table": {
        "headers": ["Thành phần", "Thay đổi", "Rủi ro"],
        "rows": [
          ["Database", "Thêm cột mới", "Thấp"],
          ["Layout UI", "Bổ sung control nhập liệu", "Thấp"]
        ]
      }
    }
  ]
}
```
