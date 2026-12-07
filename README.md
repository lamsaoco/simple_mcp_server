# `team-brain-mcp`

**On-Premise Team Knowledge Base, Skills & Office Authoring MCP Server** — máy chủ **Model Context Protocol (MCP)** chạy hoàn toàn nội bộ (chi phí bằng 0, không cần DB ngoài hay API trả phí), kết hợp **Chunked SQLite FTS5 + BM25 tiếng Việt không dấu + Code Examples Search + Recursive CTE GraphRAG + Office Write Tools**.

---

## Mục lục

- [1. Tổng quan & Kiến trúc hệ thống](#1-tổng-quan--kiến-trúc-hệ-thống)
- [2. Tính năng nổi bật](#2-tính-năng-nổi-bật)
- [3. Cấu trúc thư mục](#3-cấu-trúc-thư-mục)
- [4. Hướng dẫn sử dụng từ A–Z (Step-by-Step)](#4-hướng-dẫn-sử-dụng-từ-az-step-by-step)
- [5. Biến môi trường & Tham số CLI](#5-biến-môi-trường--tham-số-cli)
  - [5.1. Biến môi trường](#51-biến-môi-trường)
  - [5.2. Tham số CLI (`team-brain-mcp`)](#52-tham-số-cli-team-brain-mcp)
- [6. Các kịch bản triển khai & Cấu hình MCP Client](#6-các-kịch-bản-triển-khai--cấu-hình-mcp-client)
- [7. Tài liệu chi tiết 11 MCP Tools](#7-tài-liệu-chi-tiết-11-mcp-tools)
- [8. Cấu trúc SQLite Database (`.cache/team_brain.db`)](#8-cấu-trúc-sqlite-database-cacheteam_braindb)
- [9. Luồng xử lý chi tiết & Cơ chế tối ưu (`indexer.py` & `server.py`)](#9-luồng-xử-lý-chi-tiết--cơ-chế-tối-ưu-indexerpy--serverpy)
  - [9.1. Hướng tiếp cận 1: Giải thích trực quan (Dành cho người không chuyên kỹ thuật)](#91-hướng-tiếp-cận-1-giải-thích-trực-quan-dành-cho-người-không-chuyên-kỹ-thuật)
  - [9.2. Hướng tiếp cận 2: Kiến trúc & Cơ chế tối ưu chuyên sâu (Dành cho Kỹ sư / Developer)](#92-hướng-tiếp-cận-2-kiến-trúc--cơ-chế-tối-ưu-chuyên-sâu-dành-cho-kỹ-sư--developer)
  - [9.3. So sánh hiệu quả tối ưu: `team-brain-mcp` vs. Đọc `.md` thường vs. Dùng thẳng MCP PostgreSQL](#93-so-sánh-hiệu-quả-tối-ưu-team-brain-mcp-vs-đọc-md-thường-vs-dùng-thẳng-mcp-postgresql)
- [10. Quy chuẩn tổ chức dữ liệu & viết tài liệu Markdown (`knowledge_base/` & `skills/`)](#10-quy-chuẩn-tổ-chức-dữ-liệu--viết-tài-liệu-markdown-knowledge_base--skills)
  - [10.1. Quy chuẩn cây danh mục (`knowledge_base/` & `skills/`)](#101-quy-chuẩn-cây-danh-mục-knowledge_base--skills)
  - [10.2. Quy tắc đặt tên file & liên kết đồ thị (GraphRAG)](#102-quy-tắc-đặt-tên-file--liên-kết-đồ-thị-graphrag)
  - [10.3. Chuẩn YAML Frontmatter & cấu trúc Heading tối ưu cho Search](#103-chuẩn-yaml-frontmatter--cấu-trúc-heading-tối-ưu-cho-search)
  - [10.4. Gợi ý Prompt để AI Agent tự nạp & phân loại dữ liệu đúng chuẩn](#104-gợi-ý-prompt-để-ai-agent-tự-nạp--phân-loại-dữ-liệu-đúng-chuẩn)
- [11. Kiểm thử & Xử lý sự cố](#11-kiểm-thử--xử-lý-sự-cố)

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

## 9. Luồng xử lý chi tiết & Cơ chế tối ưu (`indexer.py` & `server.py`)

Mục này giải thích cách hoạt động bên trong của hai thành phần cốt lõi trong `team-brain-mcp` là [`indexer.py`](src/team_brain_mcp/indexer.py) và [`server.py`](src/team_brain_mcp/server.py) theo **2 hướng tiếp cận** để cả người dùng nghiệp vụ lẫn lập trình viên đều dễ nắm bắt:

- **Hướng tiếp cận 1 ([Mục 9.1](#91-hướng-tiếp-cận-1-giải-thích-trực-quan-dành-cho-người-không-chuyên-kỹ-thuật)):** Giải thích bằng ngôn ngữ đời thường, trực quan — dành cho BA, Tester, PM hoặc người mới sử dụng.
- **Hướng tiếp cận 2 ([Mục 9.2](#92-hướng-tiếp-cận-2-kiến-trúc--cơ-chế-tối-ưu-chuyên-sâu-dành-cho-kỹ-sư--developer)):** Sơ đồ luồng xử lý, công thức xếp hạng và cơ chế kỹ thuật chi tiết — dành cho Kỹ sư / Developer bảo trì và mở rộng.
- **So sánh thực chiến ([Mục 9.3](#93-so-sánh-hiệu-quả-tối-ưu-team-brain-mcp-vs-đọc-md-thường-vs-dùng-thẳng-mcp-postgresql)):** Tại sao nên dùng `team-brain-mcp` thay vì đọc `.md` thủ công hoặc bỏ qua kho tri thức để dùng thẳng MCP PostgreSQL dò DB — và cách kết hợp cả hai tối ưu nhất.

---

### 9.1. Hướng tiếp cận 1: Giải thích trực quan (Dành cho người không chuyên kỹ thuật)

#### Hình dung nhanh: Mô hình "Thư viện tri thức nội bộ"

Hãy tưởng tượng toàn bộ tài liệu Markdown của team là một **thư viện sách nội bộ**, trong đó hai file code giữ 2 vai trò tách biệt:

- **`indexer.py` — Bộ phận biên mục & máy tìm kiếm thông minh:** Chuyên đọc toàn bộ tài liệu, cắt nhỏ thành từng mục dễ tra, đánh số trang, cất riêng các đoạn mã mẫu vào một ngăn riêng, và vẽ sẵn bản đồ xem tài liệu nào liên quan đến tài liệu nào.
- **`server.py` — Người thủ thư trực quầy 24/7:** Đón câu hỏi từ AI Agent, cứ 15 giây lại ngó qua kệ sách một lần xem có tài liệu nào mới sửa không, giữ trật tự khi cả team cùng hỏi một lúc, và bảo vệ sổ mục lục không bị hỏng.

#### Luồng hoạt động 4 bước ngoài thực tế

```text
  [1. Bạn lưu / sửa file tài liệu .md]
                  │
                  ▼  (Cứ 15 giây ngầm kiểm tra "dấu vân tay" thư mục)
  [2. Thủ thư (server.py) phát hiện có thay đổi -> nhờ indexer.py cập nhật sổ mục lục]
                  │  (Nếu không có gì đổi -> bỏ qua ngay, không đọc lại từ đầu)
                  ▼
  [3. Bạn hỏi AI: "Quy chuẩn chạy báo cáo chậm xử lý thế nào?"]
                  │  (Thủ thư chuyển câu hỏi cho bộ tìm kiếm)
                  ▼
  [4. Bộ tìm kiếm (indexer.py) chọn đúng vài đoạn sát nhất + gợi ý tài liệu liên quan]
                  └─► AI đọc đúng phần cần thiết -> trả lời nhanh, chuẩn, không bị loãng
```

#### Hệ thống tối ưu những gì cho bạn?

##### A. Bên trong bộ biên mục & tìm kiếm (`indexer.py`)

1. **Cắt nhỏ đúng chỗ, không ném cả cuốn sách cho AI:** Thay vì gửi nguyên file dài hàng nghìn dòng khiến AI bị "ngợp" và tốn ngữ cảnh, hệ thống tự chia tài liệu theo từng đề mục lớn/nhỏ. AI chỉ đọc đúng đoạn cần thiết; khi muốn xem rộng hơn mới tự xin đọc thêm 1–2 đoạn ngay trước/sau. Đặc biệt, hệ thống đủ tinh ý để không cắt nhầm các dòng có dấu `#` nằm bên trong đoạn code mẫu.
2. **Hiểu tiếng Việt tự nhiên & từ đồng nghĩa:** Bạn gõ có dấu hay không dấu đều tìm ra. Hệ thống tự lọc bỏ các từ nối thừa (như *"là, của, làm sao, như thế nào..."*) để tập trung vào ý chính, đồng thời tự hiểu các cách gọi tương đương (ví dụ: hỏi *"chạy chậm"* vẫn tìm ra tài liệu tối ưu hiệu năng, hỏi *"file word"* vẫn hiểu là `docx`, hỏi *"chỉ đọc"* vẫn khớp với `readonly`).
3. **Chấm điểm & chọn lọc đa chiều để không bỏ sót ý:** Đoạn nào có tiêu đề khớp trực tiếp với câu hỏi sẽ được ưu tiên cao hơn; những đoạn mở đầu quá ngắn và cụt lủn bị hạ điểm nhẹ để nhường chỗ cho phần hướng dẫn chi tiết; hệ thống cũng giới hạn không lấy quá nhiều đoạn từ cùng một file để AI có góc nhìn đa dạng từ nhiều tài liệu.
4. **Tách riêng tủ "mẫu lệnh/code" & vẽ sẵn bản đồ liên kết:** Các đoạn SQL, XML, Python, PowerShell được tách vào một ngăn tra cứu riêng nên tìm mẫu lệnh rất nhanh. Ngoài ra, mọi liên kết giữa các tài liệu đều được nối sẵn hai chiều để AI dễ dàng lần theo các quy định liên quan mà không bỏ sót bước.

##### B. Bên trong người thủ thư điều phối (`server.py`)

1. **Không làm lại việc thừa — mở lên là dùng ngay:** Hệ thống lưu sẵn sổ mục lục xuống ổ đĩa và ghi nhớ "dấu vân tay" của cả thư mục tài liệu. Nếu không ai thêm hay sửa file, lần sau bật lên hệ thống dùng lại ngay sổ cũ trong tích tắc mà không phải đọc lại toàn bộ kho tài liệu.
2. **Tự cập nhật ngầm, không cần tắt mở lại:** Mỗi 15 giây, có một luồng chạy ngầm kiểm tra xem tài liệu có thay đổi không để tự làm mới sổ mục lục. Nếu gặp sự cố tạm thời (như mạng LAN chập chờn hoặc file đang bị phần mềm khác giữ), hệ thống tự bỏ qua nhẹ nhàng chứ không bị treo hay sập.
3. **Xếp hàng gọn gàng khi cả team cùng dùng chung:** Khi có nhiều người cùng tra cứu trong lúc hệ thống đang cập nhật sổ mục lục, cơ chế khóa lượt đảm bảo mọi người đều đọc dữ liệu trọn vẹn, không bị đọc nhầm bản đang ghi dở. Khi chạy server chung qua mạng LAN, hệ thống chạy ở chế độ không giữ phiên rườm rà nên nhiều máy kết nối cùng lúc vẫn nhẹ và không bị lỗi hết phiên khi khởi động lại server.
4. **An toàn với ổ mạng công ty & thư mục chỉ đọc:** Nếu kho tài liệu đặt trên ổ mạng dùng chung (`\\server\...`) hoặc thư mục bị khóa quyền ghi, hệ thống tự động đặt sổ mục lục về ổ cứng cục bộ trên máy cá nhân để tránh lỗi khóa file hoặc hỏng dữ liệu qua mạng.
5. **Báo lỗi lịch sự kèm gợi ý sửa:** Khi AI gõ nhầm tên tài liệu hoặc tìm chưa ra kết quả, thay vì trả về một lỗi kỹ thuật khó hiểu, hệ thống luôn đính kèm gợi ý bước tiếp theo (như nhắc mở danh mục tổng quát hoặc đổi từ khóa) để AI tự điều chỉnh.

#### Bảng cầu nối nhanh sang phần kỹ thuật

| Lợi ích bạn thấy | File phụ trách | Khái niệm kỹ thuật tương ứng ở [Mục 9.2](#92-hướng-tiếp-cận-2-kiến-trúc--cơ-chế-tối-ưu-chuyên-sâu-dành-cho-kỹ-sư--developer) |
|---|---|---|
| Cắt nhỏ theo mục, giữ nguyên code mẫu | `indexer.py` | `_split_markdown_chunks` + theo dõi cờ `in_fence` + `code_samples_fts` |
| Gõ không dấu / từ đồng nghĩa vẫn ra | `indexer.py` | `normalize_vi`, `VI_STOPWORDS`, `PHRASE_SYNONYMS`, `TOKEN_SYNONYMS` |
| Kết quả đúng trọng tâm, ít bị lặp 1 file | `indexer.py` | BM25 có trọng số + Multi-Signal Reranking + Diversity Capping 2 lượt |
| Lần được tài liệu liên quan hai chiều | `indexer.py` | GraphRAG với SQLite Recursive CTE (`graph_walk`) chống lặp chu trình |
| Khởi động nhanh, không đọc lại nếu file cũ | `server.py` + `indexer.py` | Persistent SQLite `WAL` + kiểm tra `dir_hash` & `SCHEMA_VERSION` |
| Nhiều người dùng LAN cùng lúc, an toàn ổ mạng | `server.py` | `_index_lock`, `stateless_http=True`, `_resolve_db_path()` fallback về `~/.cache` |

---

### 9.2. Hướng tiếp cận 2: Kiến trúc & Cơ chế tối ưu chuyên sâu (Dành cho Kỹ sư / Developer)

Phần dưới đây mô tả chi tiết luồng thực thi, cấu trúc dữ liệu, công thức chấm điểm và các cơ chế an toàn cấp mã nguồn trong [`indexer.py`](src/team_brain_mcp/indexer.py) và [`server.py`](src/team_brain_mcp/server.py).

#### 9.2.1. Bộ lập chỉ mục & tìm kiếm (`src/team_brain_mcp/indexer.py`)

##### Luồng lập chỉ mục (`Indexer.rebuild`) & Luồng tìm kiếm (`search_chunks`)

```text
[A. LUỒNG LẬP CHỈ MỤC NGUYÊN TỬ — Indexer.rebuild(data_dir, dir_hash)]
  Quét sorted(*.md) trong knowledge_base/ & skills/
        │
        ▼
  Dựng _stem_map (chỉ ánh xạ stem duy nhất, trùng tên -> None)
        │
        ▼
  Đọc từng file (utf-8-sig) ─► _parse_frontmatter (cắt BOM + tách YAML meta/body)
        │                      └─► Gộp tags + keywords + aliases -> fts_tags_val
        ▼
  _split_markdown_chunks (theo dõi cờ in_fence để không cắt nhầm # trong code block)
        ├─► Sinh chunks (chunk_id = doc_id#slug, gộp H1 vào overview)
        └─► Trích code_samples (sample_id = chunk_id:codeN, giữ nguyên language)
        │
        ▼
  Thu thập pending_edges (depends_on, related_to, [[wikilinks]])
        └─► Pha 2: _resolve_target() chuẩn hóa sang doc_id đầy đủ (tránh tự nối mình)
        │
        ▼
  1 Transaction duy nhất: DELETE cũ -> INSERT metadata/chunks/chunks_fts/code_samples/edges
        └─► Cập nhật index_state (schema_version="4", dir_hash) ─► commit() ─► PRAGMA wal_checkpoint(PASSIVE)

[B. LUỒNG TÌM KIẾM & XẾP HẠNG ĐA TÍN HIỆU — Indexer.search_chunks(query, ...)]
  Query ─► _build_query_plan()
        │    ├─ Lọc VI_STOPWORDS (giữ nguyên nếu toàn bộ đều là stopword)
        │    ├─ Tạo bigrams từ các token giữ lại (đã normalize_vi)
        │    ├─ Mở rộng PHRASE_SYNONYMS + TOKEN_SYNONYMS
        │    └─ Escape " -> "" & chỉ gắn wildcard * khi len >= 4 hoặc _is_technical_token
        ▼
  Truy xuất 2 pha trên chunks_fts (candidate_limit = max(safe_limit * 6, 30))
        ├─ Pha 1: MATCH and_query (đủ mọi nhóm khái niệm)
        └─ Pha 2 (nếu thiếu ứng viên): bổ sung từ or_query & khử trùng seen_ids
        │
        ▼
  Chấm điểm lại (Multi-Signal Reranking) trên tập ứng viên
        ├─ Batch query COUNT(*) chunks theo doc_id (tránh N+1 query)
        └─ Tính final_score = BM25 + Heading Boost + Exact Tech + Bigram + Coverage + Stub Penalty
        │
        ▼
  Đa dạng hóa 2 lượt (Diversity Capping): Lượt 1 tối đa 2 chunk/doc & 1/heading ─► Lượt 2 bù từ overflow
```

##### Các kỹ thuật tối ưu chính trong `indexer.py`

| Cơ chế | Chi tiết cài đặt & Lý do tối ưu |
|---|---|
| **Persistent WAL & Fast-Skip Rebuild** | Khởi tạo kết nối SQLite với `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`, `timeout=15.0`, `check_same_thread=False`. Hàm `needs_rebuild(dir_hash)` đối chiếu `schema_version` (hiện là `"4"`) và `dir_hash` trong `index_state` để bỏ qua hoàn toàn việc dựng lại chỉ mục khi file `.md` không đổi. Khi tái sử dụng DB có sẵn, `_load_stem_map_from_db()` nạp lại bảng ánh xạ stem trực tiếp từ `metadata`. |
| **Ghi nguyên tử & Checkpoint** | Toàn bộ quá trình xóa bảng cũ và nạp lại 6 bảng (`metadata`, `chunks`, `chunks_fts`, `code_samples`, `code_samples_fts`, `edges`) cùng `index_state` nằm trong **1 transaction duy nhất** (tự động `rollback()` nếu có lỗi). Sau `commit()`, gọi `PRAGMA wal_checkpoint(PASSIVE)` (trên DB file) để đẩy dữ liệu từ WAL sang file `.db` chính mà không chặn reader. |
| **Tách Chunk bảo vệ Code Fence** | `_split_markdown_chunks` theo dõi trạng thái `in_fence` khi gặp ```` ``` ```` để các dòng comment bắt đầu bằng `#`, `##`, `###` bên trong SQL/Python/Bash không bị cắt nhầm thành section mới. Tiêu đề H1 đầu tiên được gộp vào section mở đầu (`overview`); nếu cùng một file có hai heading trùng slug, hệ thống tự thêm hậu tố `-2`, `-3` để `chunk_id` luôn duy nhất. |
| **Chỉ mục song ngữ & Mở rộng từ khóa** | `normalize_vi()` chuyển `đ`/`Đ` thành `d`, phân rã Unicode `NFD`, loại bỏ dấu thanh (`Mn`) và chuyển chữ thường. Các bảng FTS5 (`unicode61`) lưu song song bản gốc và bản không dấu (`content_ascii`, `heading_ascii`, `title`, `heading`, `tags`). Riêng `keywords` và `aliases` trong frontmatter được ghép thêm vào `chunks_fts.tags` để tăng độ khớp khi search nhưng không làm phình `metadata.tags` khi gọi `list_catalog`. |
| **Lập kế hoạch truy vấn thông minh (`_build_query_plan`)** | Lọc bỏ hư từ tiếng Việt/Anh (`VI_STOPWORDS`); mở rộng đồng nghĩa ở 2 tầng: cụm từ (`PHRASE_SYNONYMS`, vd. `"chi doc"` → `readonly`, `"tu test"` → `selftest/simulator/cte`, `"chay cham"` → `performance/pg_stat_statements/pruning`, `"bo dau"` → `unaccent`) và từ đơn (`TOKEN_SYNONYMS`, vd. `postgres ↔ postgresql`, `ham ↔ function/ufn`, `word ↔ docx`, `excel ↔ xlsx`). Mọi token được thoát dấu `"` → `""` và bọc trích dẫn để truy vấn chứa `.`, `<`, `>`, `*` không gây lỗi cú pháp FTS5. |
| **Kiểm soát Prefix Wildcard (`*`)** | Chỉ gắn `*` cho biến thể có độ dài `>= 4` ký tự hoặc là định danh kỹ thuật (`_is_technical_token`: chứa `_`, dạng `CamelCase`, hoặc bắt đầu bằng `b00–b99`, `vb00–vb99`, `ufn`, `usp`). Âm tiết tiếng Việt ngắn (2–3 ký tự) được giữ nguyên dạng khớp chính xác để tránh bùng nổ kết quả nhiễu. |
| **Trọng số BM25 & Công thức Reranking đa tín hiệu** | SQLite FTS5 tính `bm25(chunks_fts, 0.0, 0.0, 0.0, 2.5, 6.0, 3.0, 4.0, 3.5)` (ưu tiên cao nhất cho `heading = 6.0`, tiếp theo `content = 4.0`, `content_ascii = 3.5`, `tags = 3.0`, `title = 2.5`). Sau đó `search_chunks` tính điểm tổng hợp:<br>`final_score = (bm25_pos + 5.0 * heading_hits + 4.0 * exact_tech_hits + 4.5 * phrase_body_hits + 5.5 * phrase_head_hits) * (0.25 + 0.75 * coverage_ratio) * stub_factor`<br>Trong đó: `bm25_pos = max(0.1, -raw_bm25)`; token ngắn `<= 3` ký tự không phải kỹ thuật phải khớp nguyên từ trong tập token để tính `coverage_ratio`; `exact_tech_hits` thưởng lũy tiến có trần (`1.0 + 0.35 * min(3, max_hits - 1)`, khớp ở heading nhân `2x`); `stub_factor = 0.72` giảm điểm đoạn mở đầu quá ngắn (`< 150` ký tự) của tài liệu nhiều mục. |
| **Chống N+1 & Đa dạng hóa kết quả** | Truy vấn số lượng chunk mỗi tài liệu trong 1 câu SQL `WHERE doc_id IN (...) GROUP BY doc_id`. Khi chọn top-k, lượt 1 chỉ lấy tối đa `2` chunk cho mỗi `doc_id` và `1` lần cho mỗi `heading` (đã chuẩn hóa); các kết quả dư đưa vào `overflow` để bù ở lượt 2 nếu chưa đủ `limit`. |
| **Truy vấn chuyên biệt (`get_chunk`, Code Search, GraphRAG)** | • `get_chunk(..., context=0..3)` dùng composite index `idx_chunks_doc_idx(doc_id, chunk_index)` để kéo các đoạn liền kề `BETWEEN idx - ctx AND idx + ctx` trong O(log N).<br>• `search_code_examples` truy vấn riêng `code_samples_fts` (`bm25` trọng số `heading=5.0, code=3.0, heading_ascii=2.0`), lọc `LOWER(cs.language)` và fallback `AND` → `OR`.<br>• `get_graph_neighbors` dùng **SQLite Recursive CTE (`graph_walk`)** duyệt tối đa `1..4` bước cả chiều đi lẫn chiều về (`referenced_by:<relation_type>`), chống lặp chu trình ngay trong SQL bằng `instr(gw.path, '|' || e_next.next_node || '|') = 0`, gom theo `MIN(gw.hops)` và `LEFT JOIN metadata` (mục tiêu chưa tồn tại gán `category = 'external'`). |

---

#### 9.2.2. Máy chủ điều phối & Đồng bộ (`src/team_brain_mcp/server.py`)

##### Luồng vòng đời Server & Xử lý mỗi Tool Call

```text
[A. KHỞI ĐỘNG & VÒNG ĐỜI SERVER — main()]
  _parse_args() (CLI --transport/--host/--port/--data-dir/--db-path/--sync-interval ghi đè ENV)
        │  (nếu có --data-dir -> gọi reset_default_syncer())
        ▼
  _ensure_fresh_index(force=True) ──► Đồng bộ & kiểm tra/dựng SQLite DB trước khi nhận request
        │
        ▼
  _start_background_sync(interval) ─► Tạo daemon thread "team-brain-bg-sync" (tắt nếu <= 0)
        │
        ▼
  mcp.run(...)
   ├─ transport == "stdio"            ─► Giao tiếp stdin/stdout cho IDE cục bộ
   └─ transport == "streamable-http"  ─► HTTP Server (stateless_http=True, tắt DNS rebinding check)
        │
        ▼ (finally khi thoát)
  stop_bg.set() ─► Đánh thức & dừng thread nền ngay lập tức ─► _indexer.close()

[B. LUỒNG PHỤC VỤ TOOL CALL]
  AI Client gọi Tool
   ├─ Nhóm 6 Knowledge Tools ─► _get_indexer() ─► _ensure_fresh_index(force=False) [dưới _index_lock]
   │                                ├─ DataSyncer.sync(force=False) (bỏ qua quét đĩa nếu chưa hết cooldown 5s)
   │                                ├─ _resolve_db_path() (chọn local .cache hoặc fallback ~/.cache nếu UNC/RO)
   │                                └─ Chỉ gọi rebuild() khi (sync_changed or force) AND needs_rebuild(hash)
   │                              ─► Truy vấn Indexer ─► Trả JSON UTF-8 (kèm hint nếu rỗng/không thấy)
   │
   └─ Nhóm 5 Office Tools    ─► Gọi office_tools.* (kiểm tra sandbox OFFICE_ALLOWED_ROOTS)
                                  └─ Mọi ngoại lệ được bắt qua _office_error(exc) ─► JSON {status: "error", ...}
```

##### Các cơ chế tối ưu & an toàn vận hành trong `server.py`

| Cơ chế | Chi tiết cài đặt & Lý do tối ưu |
|---|---|
| **Khóa đa luồng & Kiểm tra 2 tầng (`_index_lock` + `_ensure_fresh_index`)** | Toàn bộ thao tác kiểm tra đồng bộ, đóng/mở kết nối DB và rebuild đều nằm trong `with _index_lock:` (`threading.Lock`) để tránh xung đột giữa request MCP đồng thời và luồng sync ngầm.<br>• **Tầng 1 (Cooldown):** `DataSyncer.sync(force=False)` bỏ qua việc quét ổ đĩa nếu chưa vượt quá `KB_SYNC_COOLDOWN` (mặc định `5s`).<br>• **Tầng 2 (Hash & Schema Guard):** Chỉ gọi `_indexer.rebuild()` khi `(sync_changed or force)` **và** `_indexer.needs_rebuild(current_hash)` trả về `True`. Nếu `target_db_str` đổi giữa chừng, kết nối cũ được `close()` gọn trước khi mở mới. |
| **Background Sync chịu lỗi & tắt tức thì (`_start_background_sync`)** | Luồng nền chạy ở chế độ `daemon=True`, dùng `stop_event.wait(interval_seconds)` thay vì `time.sleep` để khi server tắt (`stop_bg.set()`), luồng nền thoát ngay mà không phải chờ hết chu kỳ. Mọi ngoại lệ tạm thời (mạng LAN chập chờn, file đang mở) đều được bắt để tránh làm chết luồng đồng bộ. |
| **Bảo vệ SQLite khỏi ổ mạng SMB/UNC & thư mục Read-only (`_resolve_db_path`)** | Thứ tự chọn nơi lưu SQLite:<br>1. `KB_DB_PATH=":memory:"` → chạy trên RAM.<br>2. `KB_DB_PATH` khác rỗng → dùng đúng đường dẫn cấu hình.<br>3. Thư mục UNC (`\\...` hoặc `//...`) → **luôn ép fallback** về `~/.cache/team-brain-mcp/<md5_12_ky_tu>/team_brain.db` vì SQLite chế độ `WAL` dễ hỏng hoặc khóa file qua giao thức SMB/UNC; đồng thời `_ensure_data_dirs()` bỏ qua việc tự tạo thư mục trên UNC.<br>4. Thư mục local → kiểm tra quyền ghi thực tế bằng file tạm `.write_probe_<pid>` rồi xóa ngay (`_is_dir_writable`); nếu ghi được thì đặt tại `<active_dir>/.cache/team_brain.db`, nếu read-only thì dùng local fallback. |
| **Tối ưu HTTP LAN (`streamable-http`)** | Chạy với `stateless_http=True` để không lưu session state trên RAM (chịu tải tốt nhiều thành viên kết nối song song, không bị lỗi hết hạn phiên khi khởi động lại server). Khi có `TransportSecuritySettings` (`mcp 2.x`), tự động đặt `enable_dns_rebinding_protection=False` để client trong mạng LAN gọi thẳng qua IPv4 nội bộ hoặc `localhost` không bị chặn HTTP 400. |
| **Tương thích ngược MCP SDK** | Ưu tiên import `MCPServer` + `TransportSecuritySettings` của `mcp 2.x`; nếu môi trường cài `mcp 1.x` sẽ tự fallback sang `FastMCP` và tắt cấu hình `transport_security`. |
| **Phản hồi JSON chuẩn hóa cho AI Agent** | Toàn bộ tool trả JSON `ensure_ascii=False, indent=2` giữ nguyên tiếng Việt có dấu. Khi không tìm thấy kết quả hoặc sai ID, các Knowledge Tools trả thêm trường `hint` gợi ý bước gọi tiếp theo (`list_catalog()`, `search_knowledge()`); `get_related` gọi `resolve_doc_id()` trước nên hỗ trợ cả tên file ngắn (stem). Nhóm 5 Office Tools bọc lỗi qua `_office_error()` trả về `{status, error_type, error}` có cấu trúc thay vì làm sập tool call. |

---

### 9.3. So sánh hiệu quả tối ưu: `team-brain-mcp` vs. Đọc `.md` thường vs. Dùng thẳng MCP PostgreSQL

Nhiều người mới dùng thường đặt câu hỏi: *"Sao không cho AI đọc thẳng mấy file `.md` trong thư mục, hoặc bỏ luôn kho tri thức rồi dùng thẳng MCP PostgreSQL query DB ra mà phân tích lại từ đầu?"*. Bảng và phân tích dưới đây chỉ ra sự khác biệt rõ rệt về **tốc độ, chi phí token, độ chính xác nghiệp vụ và tải lên hệ thống**.

#### Bảng so sánh trực diện 3 phương án

| Tiêu chí | Bỏ kho tri thức — Dùng thẳng MCP PostgreSQL | Đọc file `.md` thông thường (`read_file` / `grep`) | Dùng `team-brain-mcp` |
|---|---|---|---|
| **Ngữ cảnh nghiệp vụ, quy chuẩn & bẫy lỗi (Why & Gotchas)** | **Không có.** DB chỉ chứa cấu trúc bảng/hàm thô, không giải thích *tại sao* thiết kế vậy, quy trình liên phân hệ hay bẫy lỗi khi nâng cấp. | **Có trong file**, nhưng người/AI phải tự đoán tên file nào cần mở, dễ bỏ sót tài liệu liên quan ở thư mục khác. | **Đầy đủ & có liên kết.** Kho tri thức được phân mục chuẩn và nối mạng 2 chiều qua `get_related` (`[[wikilink]]`, `depends_on`, `related_to`). |
| **Lượng Token & Context Window** | **Rất tốn.** Phải kéo định nghĩa hàng loạt bảng, hàm, cột và dữ liệu mẫu để AI tự suy luận lại từ con số 0. | **Dễ phình context.** Mở nguyên file dài vài trăm–nghìn dòng làm AI loãng chú ý (*lost-in-the-middle*) và nhanh đầy bộ nhớ hội thoại. | **Tiết kiệm tối đa.** Chỉ trả đúng `chunk` + `snippet` liên quan nhất; cần xem thêm mới gọi `get_chunk(..., context=1..3)`. |
| **Tốc độ & Số lượt gọi Tool** | **Chậm (nhiều vòng lặp).** Mỗi phiên chat mới đều phải lặp lại chuỗi truy vấn `information_schema` / `pg_catalog` / `pg_get_functiondef`. | **Trung bình–chậm.** Phải `grep` nhiều lần rồi mở từng file kiểm tra xem có đúng đoạn mình cần không. | **Tức thì (vài mili-giây).** Truy vấn trực tiếp trên chỉ mục SQLite FTS5 (`WAL`) đã chuẩn bị sẵn. |
| **Tìm kiếm tiếng Việt & Từ đồng nghĩa** | **Không hỗ trợ.** Tên bảng/cột trong DB thường là tiếng Anh hoặc mã viết tắt (`b30...`, `ufn_...`), không tìm được theo câu hỏi tiếng Việt. | **Kém linh hoạt.** `grep` chỉ khớp chuỗi chính xác: gõ thiếu dấu, đảo từ hoặc dùng từ đồng nghĩa (vd. *"chỉ đọc"* vs `readonly`) là trượt. | **Tối ưu tiếng Việt.** Chuẩn hóa bỏ dấu (`normalize_vi`), lọc `VI_STOPWORDS`, mở rộng `PHRASE_SYNONYMS` / `TOKEN_SYNONYMS` và xếp hạng đa tín hiệu. |
| **Tra cứu Code mẫu chuẩn** | **Hạn chế.** Phải tự dò code cũ trong `pg_proc` (dễ dính code legacy) và hoàn toàn không có mẫu XML Layout, PowerShell hay quy trình thao tác. | **Thủ công.** Phải đọc lướt cả văn bản xung quanh mới tách được đoạn code mẫu nằm rải rác. | **Tách chỉ mục riêng.** `search_code_examples` tìm thẳng trong `code_samples_fts`, lọc được theo ngôn ngữ (`sql`, `xml`, `python`, `powershell`...). |
| **Dùng chung & Tự cập nhật cho cả team** | **Mất trí nhớ sau mỗi phiên.** Phiên sau hỏi lại câu tương tự vẫn phải dò DB lại từ đầu, không tích lũy được kinh nghiệm cho đồng nghiệp. | **Phân tán.** Mỗi người phải tự copy/clone đủ bộ file về máy và tự nhớ cấu trúc thư mục. | **Đồng bộ tập trung.** Chạy 1 server LAN (`streamable-http`) hoặc trỏ Shared Folder/Git, luồng nền tự cập nhật mỗi `15s`. |
| **Tải & Rủi ro lên Database thật** | **Có tải không cần thiết.** Nhiều câu dò bảng lớn/nhầm bảng cũ hoặc bảng nháp gây áp lực cho DB dùng chung. | **An toàn (0 tải DB).** Không chạm vào database ở bước tìm hiểu nghiệp vụ. | **An toàn (0 tải DB).** Mọi tra cứu tri thức đều chạy hoàn toàn trên SQLite cache nội bộ. |

#### Tối ưu cụ thể khi so với cách đọc file `.md` thông thường

1. **Đọc đúng đoạn cần đọc thay vì "nuốt" cả file dài:** Một file đặc tả phân hệ hoặc quy chuẩn có thể dài 500–2.000 dòng. Nếu dùng `read_file` đọc thẳng, AI tốn hàng nghìn token cho cả những phần không liên quan. `team-brain-mcp` cắt sẵn theo từng mục `##` / `###` và trả trước đoạn trích ngắn (`snippet`) để AI chọn đúng `chunk_id` cần đọc.
2. **Tìm theo "ý nghĩa câu hỏi" thay vì khớp từng chữ cứng nhắc:** Với `grep` thường, tìm `"quy tac bo dau"` sẽ trượt nếu tài liệu viết `"Quy tắc bỏ dấu (unaccent)"`. Trong `indexer.py`, cả câu hỏi lẫn chỉ mục đều được bỏ dấu tiếng Việt, bỏ từ nối thừa (`VI_STOPWORDS`), ghép từ đồng nghĩa và bảo vệ thuật ngữ kỹ thuật (không mở rộng wildcard bừa bãi cho từ ngắn 2–3 ký tự).
3. **Xếp hạng đa tín hiệu & chống lặp kết quả:** Đọc `.md` thường không có cơ chế đánh trọng số tiêu đề, không phạt các đoạn mở đầu cụt lủn (`stub_factor = 0.72`) và dễ bị một file dài chiếm toàn bộ kết quả. `search_chunks` kết hợp `BM25` + `Heading Boost` + `Exact Tech` + `Bigram` + `Coverage` và giới hạn tối đa `2` chunk/tài liệu ở lượt chọn đầu.
4. **Không cần nhớ tên file hay tự lần link chéo:** Khi tài liệu này nhắc tới tài liệu khác bằng `[[wikilink]]` hoặc `depends_on` / `related_to`, AI chỉ cần gọi 1 lệnh `get_related` để lấy toàn bộ bản đồ liên kết hai chiều thay vì tự đọc từng dòng rồi đi tìm từng file thủ công.

#### Tối ưu cụ thể khi so với việc bỏ kho tri thức, dùng thẳng MCP PostgreSQL

1. **Database chỉ cho biết *"cái gì đang có"*, không cho biết *"tại sao & quy chuẩn là gì"*:** Một hệ thống thực tế có rất nhiều tri thức **không hề nằm trong PostgreSQL**: sơ đồ luồng nghiệp vụ đầu-cuối giữa các phân hệ, lý do thiết kế phân vùng/bảng tạm, cấu trúc thẻ XML/JSON giao diện (`layout/`), quy tắc đóng gói nâng cấp, hay danh sách bẫy lỗi hay gặp (`gotchas`). Nếu bỏ qua kho tri thức, AI không thể tự suy ra các quy ước này từ `pg_tables`.
2. **Tránh tình trạng "mất trí nhớ" lặp đi lặp lại ở mọi câu hỏi:** Khi chỉ dùng MCP PostgreSQL, mỗi lần bạn mở một cuộc trò chuyện mới để hỏi về một nghiệp vụ, AI lại phải tốn 5–15 lượt gọi SQL để dò danh sách bảng, đọc cấu trúc cột, đọc nội dung hàm rồi mới bắt đầu phân tích lại câu hỏi. Với `team-brain-mcp`, phần kiến thức nền đó đã được đúc kết sẵn — AI nắm được bản đồ chỉ sau 1–2 lượt gọi tool.
3. **Giảm nguy cơ suy luận nhầm trên hệ thống nhiều bảng na ná nhau:** Trong DB sản phẩm lớn thường tồn tại song song bảng gốc, bảng chi tiết, bảng lịch sử, bảng nháp hoặc hàm cũ chưa kịp xóa. AI tự dò mù bằng SQL rất dễ chọn nhầm bảng hoặc hiểu sai ý nghĩa một cột cờ/trạng thái nếu không có tài liệu mô tả chuẩn từ team.
4. **Giảm tải cho máy chủ PostgreSQL dùng chung:** Tách hẳn pha **"hiểu nghiệp vụ & tìm đúng bảng/hàm"** ra khỏi PostgreSQL giúp tránh hàng loạt truy vấn `pg_catalog` hoặc `SELECT ... LIMIT` thăm dò lặp đi lặp lại lên DB thật.

#### Mô hình phối hợp tối ưu nhất: `team-brain-mcp` + `MCP PostgreSQL`

Hai công cụ này **không thay thế nhau mà bổ trợ cho nhau** theo vòng lặp khép kín:

```text
  [Câu hỏi / Yêu cầu nghiệp vụ mới]
                │
                ▼
  1. ĐỊNH VỊ BẰNG team-brain-mcp (0 tải DB, tốn vài mili-giây)
     └─► search_knowledge / get_chunk / get_related -> biết ngay đúng bảng, đúng hàm, đúng bẫy lỗi
                │
                ▼
  2. KIỂM CHỨNG BẰNG MCP PostgreSQL (1–2 câu SQL trúng đích, không dò mù)
     └─► Query đối chiếu dữ liệu thực tế hoặc chạy thử CTE giả lập trên DB sống
                │
                ▼
  3. TÍCH LŨY NGƯỢC VÀO KHO TRI THỨC (knowledge_base/*.md)
     └─► Ghi lại phát hiện mới -> background sync tự lập chỉ mục sau 15s cho cả team dùng chung
```

---

## 10. Quy chuẩn tổ chức dữ liệu & viết tài liệu Markdown (`knowledge_base/` & `skills/`)

Để công cụ tìm kiếm, trích xuất code mẫu và GraphRAG hoạt động đồng nhất khi các team hoặc AI Agent tự nạp tri thức mới, kho dữ liệu cần tuân theo **quy chuẩn cây danh mục**, **quy tắc đặt tên** và **chuẩn Markdown** dưới đây.

### 10.1. Quy chuẩn cây danh mục (`knowledge_base/` & `skills/`)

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

### 10.2. Quy tắc đặt tên file & liên kết đồ thị (GraphRAG)

1. **Mã hóa & định dạng tên file:**
   - Dùng bảng mã **UTF-8** (không cần BOM), đuôi `.md`.
   - Tên file viết **tiếng Anh hoặc tiếng Việt không dấu**, chữ thường, dùng `snake_case` cho `knowledge_base/` (ví dụ `table_conventions.md`, `03_purchasing.md`) và `kebab-case` cho `skills/` (ví dụ `pg-debugger.md`, `excel-toolkit.md`).
2. **Tên file (stem) phải duy nhất trên toàn kho:**
   - Engine lập bản đồ phân giải tự động theo tên file không đuôi (`Path(doc_id).stem`). Khi stem là duy nhất, mọi liên kết ngắn như `[[table_conventions]]` hoặc `related_to: [table_conventions]` sẽ được nối chính xác hai chiều.
   - Nếu bắt buộc có hai file trùng tên ở hai thư mục khác nhau, phải ghi **đường dẫn tương đối đầy đủ** tính từ gốc (ví dụ `knowledge_base/standards/conventions.md`).
3. **Nối mạng tri thức có chủ đích:**
   - Tài liệu trong `modules/` nên trỏ `related_to` về các file nền tảng trong `architecture/` và các phân hệ liên quan đầu-cuối (ví dụ: Mua hàng ↔ Kho ↔ Kế toán).
   - Tài liệu trong `skills/` nên khai báo `depends_on` / `related_to` tới các file quy chuẩn trong `standards/` hoặc `architecture/` để Agent tự kéo ngữ cảnh khi gọi `get_related`.

### 10.3. Chuẩn YAML Frontmatter & cấu trúc Heading tối ưu cho Search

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

### 10.4. Gợi ý Prompt để AI Agent tự nạp & phân loại dữ liệu đúng chuẩn

Khi giao cho AI Agent của team khác tự động trích xuất hoặc biên tập tài liệu mới vào kho tri thức, có thể dùng trực tiếp mẫu prompt sau:

> *Hãy tổ chức và ghi các tài liệu Markdown vào đúng cây danh mục chuẩn của `team-brain-mcp` (`knowledge_base/{architecture,modules,layout,standards,testing}/` cho tri thức tham chiếu và `skills/<domain>/` cho quy trình thao tác). Đảm bảo tên file không dấu, stem duy nhất trên toàn kho; mỗi file có đầy đủ YAML frontmatter (`title`, `summary`, `tags`, `keywords`, `aliases`, `related_to`/`depends_on`) chỉ chứa từ khóa đặc thù của chủ đề đó; chia section rõ theo `##`/`###`, gắn `[[wikilink]]` liên kết tài liệu liên quan và khai báo đúng ngôn ngữ cho mọi fenced code block. Sau khi ghi xong, kiểm tra lại tìm kiếm bằng `search_knowledge` và `get_related`.*

---

## 11. Kiểm thử & Xử lý sự cố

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
