# `team-brain-mcp`

**On-Premise Team Knowledge Base, Skills & Office Authoring MCP Server** — máy chủ **Model Context Protocol (MCP)** chạy hoàn toàn nội bộ (chi phí bằng 0, không cần DB ngoài hay API trả phí), kết hợp **Chunked SQLite FTS5 + BM25 tiếng Việt không dấu + Code Examples Search + Recursive CTE GraphRAG + Office Write Tools**.

---

## 1. Tổng quan & Kiến trúc hệ thống

`team-brain-mcp` được thiết kế theo mô hình **"Chunk → Selective Context → Code Search → Graph Expansion"**, giúp AI Agent tra cứu chính xác tài liệu kỹ thuật nội bộ mà không làm phình context window, đồng thời xuất trực tiếp tài liệu bàn giao Word / Excel / PowerPoint.

```text
+-----------------------------------------------------------------------+
|  Nguồn dữ liệu Markdown gốc (Local hoặc Shared Folder LAN / Private)  |
|  - knowledge_base/**/*.md   (Kiến trúc, Quy chuẩn, Hướng dẫn)         |
|  - skills/**/*.md           (Quy trình làm việc chuẩn cho Agent)      |
+-----------------------------------+-----------------------------------+
                                    | MD5 hash (path + mtime_ns + size)
                                    v
+-----------------------------------------------------------------------+
|  DataSyncer (sync.py) + Background Sync Thread (mỗi 15s)              |
|  - Chỉ rebuild khi dir_hash thay đổi so với index_state               |
+-----------------------------------+-----------------------------------+
                                    | Atomic Rebuild + WAL Checkpoint
                                    v
+-----------------------------------------------------------------------+
|  Persistent SQLite WAL (.cache/team_brain.db)                         |
|  - metadata / chunks / chunks_fts (unicode61 + tiếng Việt không dấu)  |
|  - code_samples / code_samples_fts (tìm riêng snippet theo ngôn ngữ)  |
|  - edges (Recursive CTE GraphRAG trên [[wikilinks]] & frontmatter)    |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|  MCPServer (server.py) — 11 MCP Tools                                 |
|  - Dual Transport: stdio (cá nhân) | streamable-http (LAN team)       |
|  - 6 Knowledge Tools + 5 Office Authoring Tools (office_tools.py)     |
+-------------------+-----------------------------------+---------------+
                    |                                   |
                    v                                   v
      AI Clients (Antigravity,                File Office đầu ra
      Cursor, Claude Code, VS Code)           (.docx, .xlsx, .pptx)
```

---

## 2. Tính năng nổi bật

- **Persistent SQLite WAL (`.cache/team_brain.db`):** Lưu chỉ mục ra file vật lý ở chế độ `WAL` (`PRAGMA journal_mode = WAL`). Khi server khởi động lại mà file `.md` không đổi hash (`index_state.dir_hash`), bỏ qua hoàn toàn bước rebuild. Có thể mở file `.db` xem song song bằng DBeaver / DB Browser for SQLite mà không gây khóa.
- **Tự động đồng bộ ngầm (Background Sync):** Luồng daemon chạy định kỳ (mặc định `15s`, cooldown `5s`) phát hiện file `.md` thêm/sửa/xóa và cập nhật DB nguyên tử trong một transaction.
- **Tìm kiếm tối ưu tiếng Việt & thuật ngữ kỹ thuật:**
  - Tách chunk theo tiêu đề `##` / `###` (`chunk_id = doc_id#slug`), hỗ trợ đọc kèm đoạn liền kề `get_chunk(..., context=0..3)`.
  - Chuẩn hóa bỏ dấu tiếng Việt (`normalize_vi`), lọc `VI_STOPWORDS`, mở rộng đồng nghĩa kỹ thuật (`PHRASE_SYNONYMS`, `TOKEN_SYNONYMS`), xếp hạng kết hợp **BM25 + Term Coverage + Heading Boost + Stub Penalty**.
  - Thoát ký tự đặc biệt an toàn cho FTS5 (`my.context_info`, `<DataSource>`, `b30*`).
- **Tìm kiếm Code Mẫu độc lập (`search_code_examples`):** Lập chỉ mục riêng cho fenced code blocks (`sql`, `xml`, `powershell`, `python`...) để Agent lấy đúng cú pháp mẫu chuẩn.
- **Lightweight GraphRAG (`get_related`):** Duyệt hai chiều qua `[[wikilinks]]`, `depends_on`, `related_to` bằng **SQLite Recursive CTE** có chống lặp chu trình.
- **5 Office Authoring Tools (`office_tools.py`):** Tạo và cập nhật `.docx`, `.xlsx`, `.pptx` hỗ trợ UTF-8 tiếng Việt, bảo toàn định dạng `run` Word, bảo toàn công thức Excel (`data_only=False`), kèm sandbox `OFFICE_ALLOWED_ROOTS`.
- **100% On-Premise & Tách biệt dữ liệu nội bộ:** Hỗ trợ chạy trực tiếp từ thư mục local / Shared Folder LAN (`KB_DATA_DIR`) hoặc Git private; file `.gitignore` mặc định loại trừ toàn bộ tri thức nội bộ, file DB cache và tài liệu xuất ra để giữ sạch mã nguồn engine.

---

## 3. Cấu trúc thư mục

```text
team-brain-mcp/
├── .gitignore                 # Loại trừ dữ liệu nội bộ, .cache/, .venv/, file Office
├── pyproject.toml             # Đóng gói hatchling, dependencies & script CLI
├── uv.lock                    # Khóa phiên bản phụ thuộc đồng nhất cho cả team
├── setup.bat / setup.ps1      # Tự cài uv + chạy uv sync + in JSON cấu hình IDE
├── start_lan_server.bat/.ps1  # Khởi chạy 1-click LAN Server (tự dò IP & sandbox)
├── README.md                  # Tài liệu hướng dẫn chi tiết
├── src/
│   └── team_brain_mcp/
│       ├── __init__.py
│       ├── sync.py            # DataSyncer (KB_DATA_DIR local/LAN hoặc Git private)
│       ├── indexer.py         # Chunker, FTS5 tiếng Việt, Code Search, GraphRAG, WAL DB
│       ├── office_tools.py    # write/update cho .docx, .xlsx, .pptx + Path Sandbox
│       └── server.py          # MCPServer (stdio / streamable-http) & 11 MCP Tools
├── knowledge_base/            # (Ignored trên Git) Kho tài liệu Markdown nội bộ
├── skills/
│   ├── office/                # Hướng dẫn xử lý tài liệu Office dùng chung
│   └── ...                    # (Ignored trên Git) Thư mục skills nội bộ
├── scripts/                   # Script tiện ích bổ sung
├── .cache/                    # (Ignored trên Git) Chứa team_brain.db vật lý
└── tests/
    ├── test_indexer.py        # Unit & integration tests cho Search, Sync, Graph, WAL DB
    └── test_office_tools.py   # Unit tests cho 5 Office tools & OFFICE_ALLOWED_ROOTS
```

---

## 4. Hướng dẫn sử dụng từ A–Z (Step-by-Step)

Quy trình từng bước dành cho người mới clone repo về lần đầu cho tới khi AI Agent tra cứu tri thức và xuất tài liệu Office thực tế.

### Cách nhanh nhất (1-Click Tự động hoàn toàn — Khuyên dùng)
Sau khi clone/copy thư mục dự án về máy, nháy đúp **`setup.bat`** (hoặc mở terminal tại thư mục `team-brain-mcp` và chạy **1 lệnh duy nhất**):
```powershell
cd team-brain-mcp
.\setup.bat
```
Script sẽ **tự động làm toàn bộ từ A–Z** (và tự vượt qua lỗi ExecutionPolicy của Windows PowerShell):
1. Kiểm tra **`uv`** (nếu máy chưa có, **tự cài `uv` qua `winget`** — `uv` sẽ tự quản lý Python `>= 3.10` và `.venv`).
2. Chạy `uv sync --extra dev` cài đặt đồng bộ toàn bộ gói phụ thuộc theo `uv.lock`.
3. Tự tạo thư mục `knowledge_base/` & `skills/` (nếu chưa có) và dựng sẵn `.cache\team_brain.db`.
4. Chạy bộ kiểm thử `uv run pytest` xác nhận mọi thứ hoạt động chuẩn.
5. Tự động in ra đoạn JSON cấu hình đã điền sẵn đúng đường dẫn trên máy bạn — chỉ việc copy dán vào Antigravity / Cursor / Claude Code / VS Code.

*(Nếu muốn chạy thành **1 Server chung cho cả team trong mạng LAN**, chỉ cần chạy `.\start_lan_server.bat` — script tự cài đặt nếu thiếu, tự dò địa chỉ IPv4 LAN, tự tạo thư mục `.\outputs` làm `OFFICE_ALLOWED_ROOTS`, và in sẵn URL `http://<IP-LAN>:8765/mcp`).*

---

### Chi tiết từng bước (Nếu muốn tự thao tác hoặc dùng Linux/macOS)

### Bước 1: Lấy mã nguồn về máy
Clone repo về thư mục làm việc của bạn (ví dụ `D:\Workspaces\team-brain-mcp`):
```powershell
git clone <URL_REPO_CUA_BAN> team-brain-mcp
cd team-brain-mcp
```
*(Nếu không dùng Git, chỉ cần copy toàn bộ thư mục dự án từ máy chủ nội bộ về máy).*

### Bước 2: Cài đặt môi trường bằng `uv` (Khuyên dùng)
`uv` tự động tạo `.venv`, tải đúng Python `>= 3.10` (nếu máy thiếu) và cài đặt đồng bộ theo `uv.lock`:

- **Cách 1: Dùng `uv` (nhanh hơn 10–50x so với `pip`):**
  ```powershell
  uv sync --extra dev
  ```
- **Cách 2: Dùng `venv` + `pip` truyền thống (dự phòng nếu không dùng `uv`):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
  ```

### Bước 3: Nạp dữ liệu `knowledge_base/` & `skills/` nội bộ
Vì `.gitignore` mặc định loại trừ các tài liệu nội bộ, sau khi mới clone về máy sẽ chưa có dữ liệu tri thức riêng của team. Hãy chọn **1 trong 2 cách**:
- **Cách 3a (Lưu ngay trong repo):** Copy các thư mục/file `.md` nội bộ của team vào `knowledge_base/` và `skills/` bên trong `team-brain-mcp`.
- **Cách 3b (Trỏ sang thư mục dùng chung / ổ mạng LAN):** Giữ nguyên repo sạch và trỏ biến môi trường `KB_DATA_DIR` về thư mục chứa `knowledge_base/` & `skills/` (ví dụ `\\fileserver\TeamShare\team-brain-data`).

Để tạo nhanh 1 file mẫu kiểm tra ngay (nếu chưa có dữ liệu sẵn):
```powershell
New-Item -ItemType Directory -Path "knowledge_base" -Force | Out-Null
@'
---
title: "Quy chuẩn SQL Nội bộ"
summary: "Các quy tắc viết câu lệnh SQL an toàn và tối ưu hiệu năng."
tags: [sql, standards]
---

# Quy chuẩn SQL Nội bộ

## 1. Quy tắc truy vấn bảng lớn
Luôn lọc theo khóa phân vùng và tránh bọc hàm lên cột ngày tháng.
'@ | Set-Content -Path "knowledge_base\sql_standards.md" -Encoding UTF8
```

### Bước 4: Chạy kiểm thử & Kiểm tra CLI
Xác nhận toàn bộ module chạy ổn định trước khi gắn vào IDE:
```powershell
uv run pytest -v
uv run team-brain-mcp --help
```

### Bước 5: Kết nối vào AI Client (Antigravity / Cursor / Claude Code / VS Code)
1. Chọn **Kịch bản A** (chạy `stdio` trên máy cá nhân) hoặc **Kịch bản B** (trỏ vào Server `streamable-http` chung của team trong mạng LAN) ở **Mục 6** bên dưới.
2. Dán đoạn cấu hình JSON vào file cấu hình MCP của IDE (đổi đúng đường dẫn tới `.venv\Scripts\team-brain-mcp.exe` và `KB_DATA_DIR` thực tế trên máy bạn).
3. Khởi động lại / Reload danh sách MCP Server trong IDE và kiểm tra thấy đủ **11 tools** (`list_catalog`, `search_knowledge`, `get_chunk`, `search_code_examples`, `get_related`, `read_document`, `write_docx`, `update_docx`, `write_xlsx`, `update_xlsx`, `write_pptx`).

### Bước 6: Quy trình làm việc & Cập nhật tri thức hằng ngày
1. **Tra cứu khi code / thiết kế:** Yêu cầu AI Agent *"Hãy tìm trong team-brain-mcp quy chuẩn về..."* → Agent sẽ tự gọi `search_knowledge` → `get_chunk` → `search_code_examples` → `get_related` để lấy đúng ngữ cảnh chuẩn của team.
2. **Xuất tài liệu bàn giao:** Yêu cầu AI *"Xuất phương án vừa chốt ra file Word tại `D:\Outputs\PhuongAn.docx`"* hoặc *"Tạo bảng testcase Excel tại `D:\Outputs\TestCases.xlsx`"* → Agent sẽ gọi `write_docx` / `write_xlsx` / `write_pptx`.
3. **Cập nhật tri thức mới:** Khi bạn thêm hoặc sửa bất kỳ file `.md` nào trong `knowledge_base/` hoặc `skills/`, luồng đồng bộ ngầm (mỗi `15s`) sẽ tự phát hiện thay đổi và cập nhật lại `.cache/team_brain.db` — **không cần tắt mở lại server**.
4. **Kiểm tra DB trực quan (tùy chọn):** Mở file `.cache/team_brain.db` bằng **DBeaver** hoặc **DB Browser for SQLite** (hỗ trợ đọc song song nhờ chế độ `WAL`) để xem bảng `metadata`, `chunks`, `code_samples`, `edges` và `index_state`.

---

## 5. Biến môi trường & Tham số CLI

### 5.1. Biến môi trường
| Biến môi trường | Mặc định | Mô tả |
|---|---|---|
| `KB_DATA_DIR` | Thư mục gốc dự án | Đường dẫn chứa `knowledge_base/` và `skills/` (hỗ trợ cả đường dẫn local lẫn UNC LAN như `\\server\Share\team-brain`). |
| `KB_DB_PATH` | `<KB_DATA_DIR>\.cache\team_brain.db` | Đường dẫn file SQLite vật lý. Đặt `:memory:` nếu chỉ muốn chạy trên RAM khi test nhanh. |
| `KB_REPO_URL` | `""` *(tắt)* | URL kho Git private nội bộ (chỉ dùng khi `KB_DATA_DIR` để trống). |
| `KB_CACHE_DIR` | `~/.cache/team-brain-mcp` | Thư mục clone cache khi dùng chế độ `KB_REPO_URL`. |
| `KB_SYNC_COOLDOWN` | `5` | Thời gian tối thiểu (giây) giữa 2 lần tính lại hash MD5 thư mục. |
| `KB_SYNC_INTERVAL` | `15` | Chu kỳ (giây) của luồng đồng bộ ngầm tự cập nhật DB. Đặt `0` để tắt background thread. |
| `MCP_TRANSPORT` | `stdio` | Giao thức mặc định (`stdio` hoặc `streamable-http`). |
| `MCP_HOST` | `127.0.0.1` | Địa chỉ bind khi chạy `streamable-http` (đặt `0.0.0.0` để mở trong LAN). |
| `MCP_PORT` | `8765` | Cổng HTTP khi chạy `streamable-http`. |
| `OFFICE_ALLOWED_ROOTS` | `""` *(không giới hạn)* | Danh sách thư mục được phép ghi file Office, phân tách bằng `;` trên Windows (hoặc `:` trên Linux/macOS). **Khuyên dùng khi chạy LAN Server.** |

### 5.2. Tham số CLI (`team-brain-mcp`)
```text
team-brain-mcp [--transport {stdio,streamable-http}]
               [--host HOST]
               [--port PORT]
               [--data-dir DATA_DIR]
               [--db-path DB_PATH]
               [--sync-interval SECONDS]
```

---

## 6. Các kịch bản triển khai & Cấu hình MCP Client

### Kịch bản A: Chạy Local `stdio` trên máy cá nhân (Dùng `uv` hoặc `uvx`)
Phù hợp khi làm việc cá nhân hoặc cả team dùng chung một thư mục tài liệu trên ổ mạng nội bộ mà không cần dựng server riêng.

- **Cách A1 (Chạy từ thư mục đã clone — khuyên dùng):**
```json
{
  "mcpServers": {
    "team-brain-mcp": {
      "command": "uv",
      "args": ["--directory", "e:\\AntiGravity_WorkSpaces\\PTSP_MCP\\team-brain-mcp", "run", "team-brain-mcp", "--transport", "stdio"],
      "env": {
        "KB_DATA_DIR": "e:\\AntiGravity_WorkSpaces\\PTSP_MCP\\team-brain-mcp",
        "KB_SYNC_INTERVAL": "15"
      }
    }
  }
}
```
- **Cách A2 (Chạy trực tiếp qua `uvx` từ GitHub — không cần tự clone hay tạo `.venv`):**
```json
{
  "mcpServers": {
    "team-brain-mcp": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/lamsaoco/simple_mcp_server.git", "team-brain-mcp"],
      "env": {
        "KB_DATA_DIR": "D:\\TeamBrainData"
      }
    }
  }
}
```
*(Nếu dùng ổ mạng dùng chung, đổi `KB_DATA_DIR` thành `\\\\fileserver\\TeamShare\\team-brain-data`; server tự động chuyển cache SQLite về máy local).*

### Kịch bản B: Chạy 1 Server tập trung trong mạng LAN (`streamable-http`)
Phù hợp triển khai cho cả team: chỉ cần chạy trên **1 máy chủ nội bộ**, các thành viên không cần cài Python, không cần clone file về máy.

Khởi chạy trên máy chủ LAN (hoặc chạy nhanh `.\start_lan_server.bat`):
```powershell
$env:OFFICE_ALLOWED_ROOTS = "D:\TeamOutputs"
uv run team-brain-mcp `
  --transport streamable-http `
  --host 0.0.0.0 `
  --port 8765 `
  --data-dir "D:\TeamBrainData"
```

Cấu hình trên máy thành viên:
```json
{
  "mcpServers": {
    "team-brain-mcp": {
      "type": "http",
      "url": "http://<IP-MAY-CHU-LAN>:8765/mcp"
    }
  }
}
```

### Kịch bản C: Đồng bộ qua Git Private nội bộ (GitLab / Gitea / Bare Repo LAN)
```json
{
  "mcpServers": {
    "team-brain-mcp": {
      "command": "e:\\AntiGravity_WorkSpaces\\PTSP_MCP\\team-brain-mcp\\.venv\\Scripts\\team-brain-mcp.exe",
      "args": ["--transport", "stdio"],
      "env": {
        "KB_REPO_URL": "http://git.internal.local/team/knowledge-base.git",
        "KB_SYNC_COOLDOWN": "60"
      }
    }
  }
}
```
*(Nếu mất mạng, server tự động fallback về cache tại `~/.cache/team-brain-mcp` với timeout Git `10s`).*

---

## 7. Tài liệu chi tiết 11 MCP Tools

### Nhóm 1: Tra cứu Tri thức & Đồ thị (6 Tools)

| Tool | Tham số | Công dụng & Lưu ý sử dụng |
|---|---|---|
| `list_catalog` | `category?: str`, `tag?: str` | Liệt kê danh mục tài liệu (`knowledge_base` hoặc `skills`) kèm `title`, `summary`, `tags`. |
| `search_knowledge` | `query: str`, `category?: str`, `tag?: str`, `limit: int = 5` | Tìm kiếm ở cấp độ **chunk**, hỗ trợ tiếng Việt có dấu & không dấu, trả về `chunk_id`, `heading`, `snippet`, `score`. |
| `get_chunk` | `chunk_id: str`, `context: int = 0` | Đọc toàn bộ nội dung section theo `chunk_id`; đặt `context=1..3` để kéo thêm các đoạn liền kề trước/sau. |
| `search_code_examples` | `query: str`, `lang?: str`, `limit: int = 5` | Tìm riêng trong các fenced code block (lọc được theo `sql`, `xml`, `powershell`, `python`...). |
| `get_related` | `doc_id: str`, `max_depth: int = 2` | Duyệt đồ thị `[[wikilinks]]`, `depends_on`, `related_to` theo cả 2 chiều (chấp nhận `doc_id` đầy đủ hoặc stem ngắn). |
| `read_document` | `doc_id: str` | Đọc nguyên văn toàn bộ file Markdown (chỉ dùng khi cần ngữ cảnh trọn vẹn cả file). |

### Nhóm 2: Ghi & Chỉnh sửa Tài liệu Office (5 Tools)

| Tool | Tham số chính | Công dụng & Cơ chế an toàn |
|---|---|---|
| `write_docx` | `file_path`, `title`, `sections`, `overwrite=False` | Tạo file Word `.docx` font `Calibri` hỗ trợ tiếng Việt UTF-8; hỗ trợ `heading`, `level`, `paragraphs`, `bullets`, `table`, `code` (`Consolas`). |
| `update_docx` | `file_path`, `replacements`, `append_sections` | Thay thế placeholder `{old: new}` trong body và bảng mà **bảo toàn style của `run`**; tùy chọn nối thêm các section mới. |
| `write_xlsx` | `file_path`, `sheets`, `overwrite=False` | Tạo file Excel `.xlsx` nhiều sheet; tự tô header `#D9E1F2` + in đậm, đóng băng dòng 1, căn độ rộng cột (12–60), hỗ trợ công thức `=...`. |
| `update_xlsx` | `file_path`, `sheet_name`, `cell_updates`, `append_rows`, `create_sheet_if_missing=False` | Mở bằng `data_only=False` để **giữ nguyên 100% công thức Excel** khi sửa ô (`{"B2": 15}`) hoặc nối thêm dòng mới. |
| `write_pptx` | `file_path`, `title`, `slides`, `subtitle=""`, `overwrite=False` | Tạo bộ slide PowerPoint 16:9 gồm slide bìa, slide bullet, slide bảng và speaker notes. |

#### Ví dụ payload JSON cho Office Tools
```json
// 1. write_docx
{
  "file_path": "D:\\Outputs\\KeHoachKyThuat.docx",
  "title": "Phương án Kỹ thuật",
  "sections": [
    {
      "heading": "1. Tổng quan",
      "level": 1,
      "paragraphs": ["Áp dụng cho hệ thống {{SYSTEM_NAME}}."],
      "bullets": ["Chuẩn hóa schema", "Kiểm tra hiệu năng"],
      "table": {
        "headers": ["Hạng mục", "Trạng thái"],
        "rows": [["Database", "Sẵn sàng"]]
      },
      "code": "SELECT version();"
    }
  ]
}

// 2. write_xlsx
{
  "file_path": "D:\\Outputs\\MaTranKiemThu.xlsx",
  "sheets": [
    {
      "name": "TestCases",
      "headers": ["Mã TC", "Giá trị", "Ghi chú"],
      "rows": [
        ["TC01", 10, "Hợp lệ"],
        ["TC02", 20, "Biên"],
        ["Tổng", "=SUM(B2:B3)", "Công thức tự động"]
      ]
    }
  ]
}
```

---

## 8. Cấu trúc SQLite Database (`.cache/team_brain.db`)

| Bảng | Loại | Vai trò |
|---|---|---|
| `index_state` | Table | Lưu `schema_version`, `data_dir`, `dir_hash`, `updated_at` để quyết định có cần rebuild khi khởi động lại hay không. |
| `metadata` | Table | Thông tin cấp tài liệu (`doc_id`, `category`, `title`, `summary`, `tags`, `raw_content`). |
| `chunks` | Table | Nội dung từng mục đã tách theo `##`/`###` (`chunk_id`, `doc_id`, `chunk_index`, `heading`, `content`). |
| `chunks_fts` | Virtual FTS5 (`unicode61`) | Chỉ mục tìm kiếm toàn văn trên tiêu đề, heading, tags, nội dung gốc và nội dung không dấu (`content_ascii`). |
| `code_samples` | Table | Các đoạn code block trích xuất từ Markdown (`sample_id`, `chunk_id`, `language`, `heading`, `code`). |
| `code_samples_fts` | Virtual FTS5 (`unicode61`) | Chỉ mục tìm kiếm code mẫu. |
| `edges` | Table | Cạnh đồ thị có hướng (`source`, `target`, `relation_type`: `depends_on`, `related_to`, `mentions`). |

Bạn có thể mở trực tiếp file `.cache/team_brain.db` bằng **DBeaver** hoặc **DB Browser for SQLite** (chế độ `WAL` cho phép đọc song song ngay cả khi MCP server đang chạy).

---

## 9. Quy chuẩn tổ chức dữ liệu & viết tài liệu Markdown (`knowledge_base/` & `skills/`)

Để công cụ tìm kiếm, trích xuất code mẫu và GraphRAG hoạt động đồng nhất khi các team hoặc AI Agent tự nạp tri thức mới, kho dữ liệu cần tuân theo **quy chuẩn cây danh mục**, **quy tắc đặt tên** và **chuẩn Markdown** dưới đây.

### 9.1. Quy chuẩn cây danh mục (`knowledge_base/` & `skills/`)

Server chỉ lập chỉ mục các file `.md` nằm trong hai thư mục gốc là `knowledge_base/` (`category = knowledge_base`) và `skills/` (`category = skills`):

```text
<KB_DATA_DIR>/
├── knowledge_base/                  # Tri thức tham chiếu tĩnh (kiến trúc, quy chuẩn, đặc tả)
│   ├── architecture/                # Kiến trúc hệ thống, luồng dữ liệu, cơ chế đấu nối, vòng đời xử lý
│   ├── modules/                     # Bản đồ nghiệp vụ theo phân hệ (khuyên dùng thêm 00_module_map.md)
│   │   ├── 00_module_map.md         # Mục lục tổng hợp: phân hệ <-> bảng/dịch vụ chính <-> mã chứng từ
│   │   ├── 03_purchasing.md         # Đặc tả từng phân hệ (cây chức năng, chứng từ, danh mục, báo cáo)
│   │   └── ...
│   ├── layout/                      # Đặc tả giao diện, cấu trúc form/XML/JSON UI, màn hình duyệt & báo cáo
│   ├── standards/                   # Quy ước đặt tên bảng/cột/hàm/view, chuẩn hiệu năng, lỗi thường gặp (gotchas)
│   └── testing/                     # Mẫu kịch bản kiểm thử (selftest), quy chuẩn bàn giao kết quả test
└── skills/                          # Quy trình thao tác chuẩn (Playbook nhiều bước cho AI Agent)
    ├── office/                      # Kỹ năng tạo/sửa Word, Excel, PowerPoint dùng chung
    └── <domain>/                    # Kỹ năng chuyên biệt theo hệ thống/dự án (ví dụ: debug SQL, tạo test data...)
```

**Nguyên tắc phân loại nhanh giữa `knowledge_base/` và `skills/`:**

| Thư mục | Bản chất nội dung | Khi nào đặt file vào đây? |
|---|---|---|
| `knowledge_base/architecture/` | **Tại sao & Tổng thể** | Sơ đồ liên kết nhiều lớp, vòng đời dữ liệu, cơ chế phân quyền/duyệt, danh mục bảng gốc. |
| `knowledge_base/modules/` | **Bản đồ nghiệp vụ** | Chi tiết từng phân hệ/module nghiệp vụ: cây menu chức năng, chứng từ, bảng nguồn, báo cáo. |
| `knowledge_base/layout/` | **Cấu trúc hiển thị** | Đặc tả thẻ cấu hình giao diện, control, quy tắc binding/validation trên form hoặc báo cáo. |
| `knowledge_base/standards/` | **Quy chuẩn & Bẫy lỗi** | Naming convention, quy tắc tối ưu truy vấn, lưu ý đóng gói nâng cấp, các gotcha dễ sai. |
| `knowledge_base/testing/` | **Mẫu kiểm thử** | Template self-test, checklist nghiệm thu, quy chuẩn trình bày bằng chứng kiểm thử. |
| `skills/<domain>/` | **Làm như thế nào (How-to)** | Hướng dẫn từng bước để Agent thực thi một tác vụ cụ thể (kèm lệnh mẫu, điều kiện tiên quyết, verify). |

### 9.2. Quy tắc đặt tên file & liên kết đồ thị (GraphRAG)

1. **Mã hóa & định dạng tên file:**
   - Dùng bảng mã **UTF-8** (không cần BOM), đuôi `.md`.
   - Tên file viết **tiếng Anh hoặc tiếng Việt không dấu**, chữ thường, dùng `snake_case` cho `knowledge_base/` (ví dụ `table_conventions.md`, `03_purchasing.md`) và `kebab-case` cho `skills/` (ví dụ `pg-debugger.md`, `excel-toolkit.md`).
2. **Tên file (stem) phải duy nhất trên toàn kho:**
   - Engine lập bản đồ phân giải tự động theo tên file không đuôi (`Path(doc_id).stem`). Khi stem là duy nhất, mọi liên kết ngắn như `[[table_conventions]]` hoặc `related_to: [table_conventions]` sẽ được nối chính xác hai chiều.
   - Nếu bắt buộc có hai file trùng tên ở hai thư mục khác nhau, phải ghi **đường dẫn tương đối đầy đủ** tính từ gốc (ví dụ `knowledge_base/standards/conventions.md`).
3. **Nối mạng tri thức có chủ đích:**
   - Tài liệu trong `modules/` nên trỏ `related_to` về các file nền tảng trong `architecture/` và các phân hệ liên quan đầu-cuối (ví dụ: Mua hàng ↔ Kho ↔ Kế toán).
   - Tài liệu trong `skills/` nên khai báo `depends_on` / `related_to` tới các file quy chuẩn trong `standards/` hoặc `architecture/` để Agent tự kéo ngữ cảnh khi gọi `get_related`.

### 9.3. Chuẩn YAML Frontmatter & cấu trúc Heading tối ưu cho Search

Để `search_knowledge`, `get_chunk` và `search_code_examples` đạt độ chính xác cao nhất, mỗi file `.md` nên tuân theo mẫu:

````markdown
---
title: "Tiêu đề ngắn gọn, chứa từ khóa chính"
summary: "Tóm tắt 1-2 câu mục đích và phạm vi của tài liệu."
tags: [postgresql, standards, performance]
keywords: [từ khóa đặc thù tiếng Việt, tên bảng hoặc mã nghiệp vụ riêng]
aliases: [tu khoa khong dau, ten goi khac]
depends_on: [table_conventions]
related_to: [view_conventions]
---

# Tiêu đề tài liệu

## 1. Mục tiêu & Quy tắc
Viết rõ ràng theo từng mục `##` / `###` để bộ tách chunk tạo đúng `doc_id#slug`.
Tham chiếu tới tài liệu khác bằng `[[view_conventions]]`.

```sql
-- Đặt code mẫu chuẩn trong fenced code block có gắn đúng tên ngôn ngữ (sql, xml, python, powershell...)
SELECT 1;
```
````

**Lưu ý tối ưu chỉ mục tìm kiếm:**
- **`tags` vs `keywords`/`aliases`:** `tags` dùng cho phân loại tổng quát; `keywords` và `aliases` được ghép trực tiếp vào từng chunk để tăng khả năng khớp từ khóa tiếng Việt không dấu hoặc tên gọi nghiệp vụ đặc thù. **Chỉ gắn từ khóa đặc trưng của tài liệu đó**, tránh nhồi các từ khóa chung chung (như `sql`, `xml`, `layout`, `trigger`) vào quá nhiều file gây loãng thứ hạng tìm kiếm.
- **Tách mục `##` / `###` hợp lý:** Mỗi mục con sẽ thành 1 chunk độc lập (`doc_id#slug`). Giữ độ dài mỗi mục vừa phải, tiêu đề mô tả rõ nội dung để `Heading Boost` phát huy tác dụng.
- **Gắn ngôn ngữ cho code block:** Luôn ghi rõ thẻ ngôn ngữ sau dấu ```` ``` ```` (`sql`, `xml`, `powershell`, `python`...) để `search_code_examples(..., lang="...")` lọc chính xác.

### 9.4. Gợi ý Prompt để AI Agent tự nạp & phân loại dữ liệu đúng chuẩn

Khi giao cho AI Agent của team khác tự động trích xuất hoặc biên tập tài liệu mới vào kho tri thức, có thể dùng trực tiếp mẫu prompt sau:

> *Hãy tổ chức và ghi các tài liệu Markdown vào đúng cây danh mục chuẩn của `team-brain-mcp` (`knowledge_base/{architecture,modules,layout,standards,testing}/` cho tri thức tham chiếu và `skills/<domain>/` cho quy trình thao tác). Đảm bảo tên file không dấu, stem duy nhất trên toàn kho; mỗi file có đầy đủ YAML frontmatter (`title`, `summary`, `tags`, `keywords`, `aliases`, `related_to`/`depends_on`) chỉ chứa từ khóa đặc thù của chủ đề đó; chia section rõ theo `##`/`###`, gắn `[[wikilink]]` liên kết tài liệu liên quan và khai báo đúng ngôn ngữ cho mọi fenced code block. Sau khi ghi xong, kiểm tra lại tìm kiếm bằng `search_knowledge` và `get_related`.*

---

## 10. Kiểm thử & Xử lý sự cố

### Chạy bộ kiểm thử
```powershell
cd e:\AntiGravity_WorkSpaces\PTSP_MCP\team-brain-mcp
.\.venv\Scripts\pytest.exe -v
```
- `tests/test_indexer.py`: Kiểm thử `normalize_vi`, tách chunk + context, escape FTS5, Code Search, GraphRAG chống chu trình, `DataSyncer` cooldown, và Persistent SQLite WAL.
- `tests/test_office_tools.py`: Kiểm thử `write_docx`, `update_docx` bảo toàn `run.bold`, `write_xlsx`, `update_xlsx` bảo toàn công thức, `write_pptx`, sandbox `OFFICE_ALLOWED_ROOTS`, và kiểm tra đăng ký đủ 11 MCP tools.

### Troubleshooting nhanh
- **Đã sửa file `.md` nhưng search chưa thấy:** Mặc định background sync chạy mỗi `15s` với cooldown `5s`. Có thể giảm `KB_SYNC_COOLDOWN=1` và `KB_SYNC_INTERVAL=5` khi đang biên tập nhiều.
- **Lỗi `PermissionError: ... outside OFFICE_ALLOWED_ROOTS`:** Kiểm tra lại biến môi trường `OFFICE_ALLOWED_ROOTS` và đảm bảo đường dẫn file đầu ra nằm bên trong thư mục được cấp phép.
- **Lỗi `FileExistsError` khi dùng `write_docx`/`write_xlsx`/`write_pptx`:** Truyền thêm `"overwrite": true` hoặc dùng `update_docx`/`update_xlsx` nếu muốn chỉnh sửa file sẵn có.
- **Lỗi `ModuleNotFoundError: No module named 'mcp.server.fastmcp'` ở môi trường tự cài:** Server đã hỗ trợ `mcp 2.x` (`MCPServer` trong `mcp.server.mcpserver`) và tự fallback về `FastMCP` nếu cài `mcp 1.x`; hãy dùng đúng Python trong `.venv`.
- **Lỗi HTTP `400 Direct IP access is not allowed` khi kết nối `streamable-http` trong mạng công ty:** Do Proxy công ty chặn kết nối trực tiếp tới IP nội bộ. Hãy thêm dải IP LAN/localhost vào ngoại lệ proxy (`NO_PROXY=127.0.0.1,localhost,192.168.0.0/16,10.0.0.0/8`).
