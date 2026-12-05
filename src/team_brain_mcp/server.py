"""MCP server entry point exposing chunked search, code search, and GraphRAG tools."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
    from mcp.server.transport_security import TransportSecuritySettings
except ImportError:  # pragma: no cover - compatibility with mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[no-redef]
    TransportSecuritySettings = None  # type: ignore[assignment,misc]

from team_brain_mcp import office_tools
from team_brain_mcp.indexer import Indexer
from team_brain_mcp.sync import get_default_syncer, reset_default_syncer

mcp = MCPServer(
    name="TeamBrainMCP",
    instructions=(
        "Internal team knowledge base, skills, and Office authoring server. "
        "Start with search_knowledge or list_catalog, read targeted sections via get_chunk, "
        "look up SQL/XML snippets via search_code_examples, expand context via get_related, "
        "and generate/update Word, Excel, and PowerPoint deliverables with write_docx/update_docx/"
        "write_xlsx/update_xlsx/write_pptx."
    ),
)

_indexer: Indexer | None = None
_index_lock = threading.Lock()


def _is_dir_writable(directory: Path) -> bool:
    """Return True if a directory can be created and written to safely."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".write_probe_{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _resolve_db_path(active_dir: Path) -> Path | str:
    """Resolve the SQLite file path, falling back to local cache for UNC/read-only paths."""
    env_db = os.environ.get("KB_DB_PATH", "").strip()
    if env_db == ":memory:":
        return ":memory:"
    if env_db:
        return Path(env_db).expanduser().resolve()

    raw_str = str(active_dir)
    local_fallback = (
        Path.home()
        / ".cache"
        / "team-brain-mcp"
        / hashlib.md5(raw_str.encode("utf-8")).hexdigest()[:12]
        / "team_brain.db"
    )
    # SQLite WAL mode is unsafe over SMB/UNC shares and fails on read-only folders.
    if raw_str.startswith("\\\\") or raw_str.startswith("//"):
        return local_fallback

    preferred_cache = active_dir / ".cache"
    if _is_dir_writable(preferred_cache):
        return preferred_cache / "team_brain.db"
    return local_fallback


def _ensure_data_dirs(active_dir: Path) -> None:
    """Auto-create empty knowledge_base/ and skills/ folders on writable local setups."""
    raw_str = str(active_dir)
    if raw_str.startswith("\\\\") or raw_str.startswith("//"):
        return
    for sub in ("knowledge_base", "skills"):
        try:
            (active_dir / sub).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass


def _get_indexer() -> Indexer:
    """Return the active Indexer instance, ensuring it is initialized."""
    _ensure_fresh_index()
    assert _indexer is not None
    return _indexer


def _ensure_fresh_index(force: bool = False) -> None:
    """Sync the active data directory and rebuild the persistent SQLite DB only when changed."""
    global _indexer
    with _index_lock:
        syncer = get_default_syncer()
        active_dir, sync_changed = syncer.sync(force=force)
        _ensure_data_dirs(active_dir)
        current_hash = syncer.last_hash

        target_db = _resolve_db_path(active_dir)
        target_db_str = ":memory:" if target_db == ":memory:" else str(target_db)
        if _indexer is None or _indexer.db_path_str != target_db_str:
            if _indexer is not None:
                _indexer.close()
            _indexer = Indexer(db_path=target_db)

        if (sync_changed or force) and _indexer.needs_rebuild(current_hash):
            _indexer.rebuild(active_dir, dir_hash=current_hash)


def _start_background_sync(interval_seconds: float) -> threading.Event | None:
    """Start a daemon thread that periodically refreshes the persistent SQLite DB on file changes."""
    if interval_seconds <= 0:
        return None
    stop_event = threading.Event()

    def _worker() -> None:
        while not stop_event.wait(interval_seconds):
            try:
                _ensure_fresh_index(force=False)
            except Exception:
                # Never crash background sync on transient filesystem or network errors.
                pass

    thread = threading.Thread(target=_worker, name="team-brain-bg-sync", daemon=True)
    thread.start()
    return stop_event


@mcp.tool()
def list_catalog(category: str | None = None, tag: str | None = None) -> str:
    """List available knowledge base documents and skills with concise summaries.

    Args:
        category: Optional filter ('knowledge_base' or 'skills').
        tag: Optional tag substring filter (e.g. 'partition', 'layout', 'testing').
    """
    items = _get_indexer().list_catalog(category=category, tag=tag)
    if not items:
        return json.dumps(
            {
                "count": 0,
                "items": [],
                "hint": "No matching documents. Try calling list_catalog() without filters.",
            },
            ensure_ascii=False,
            indent=2,
        )
    return json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=2)


@mcp.tool()
def search_knowledge(
    query: str,
    category: str | None = None,
    tag: str | None = None,
    limit: int = 5,
) -> str:
    """Search knowledge base documents and skills at section/chunk granularity.

    Supports both accented and unaccented Vietnamese queries (e.g. 'quy tac partition'
    or 'quy tắc partition') ranked by BM25. After finding relevant chunks, call
    `get_chunk` to read the full section or `get_related` to discover linked docs.

    Args:
        query: Search keywords or technical terms.
        category: Optional filter ('knowledge_base' or 'skills').
        tag: Optional tag filter.
        limit: Maximum number of chunks to return (1-25).
    """
    hits = _get_indexer().search_chunks(query=query, category=category, tag=tag, limit=limit)
    if not hits:
        return json.dumps(
            {
                "query": query,
                "count": 0,
                "results": [],
                "hint": "No matching chunks found. Try broader keywords or call list_catalog().",
            },
            ensure_ascii=False,
            indent=2,
        )
    return json.dumps({"query": query, "count": len(hits), "results": hits}, ensure_ascii=False, indent=2)


@mcp.tool()
def get_chunk(chunk_id: str, context: int = 0) -> str:
    """Retrieve a specific section chunk by chunk_id returned from search_knowledge.

    Args:
        chunk_id: Exact chunk_id (e.g. 'knowledge_base/standards/partition_rules.md#quy-tac-viet-sql').
        context: Number of neighboring sections before and after to include (0 to 3).
    """
    chunk = _get_indexer().get_chunk(chunk_id=chunk_id, context=context)
    if chunk is None:
        return json.dumps(
            {
                "error": f"Chunk '{chunk_id}' not found.",
                "hint": "Call search_knowledge() first to obtain a valid chunk_id.",
            },
            ensure_ascii=False,
            indent=2,
        )
    return json.dumps(chunk, ensure_ascii=False, indent=2)


@mcp.tool()
def search_code_examples(query: str, lang: str | None = None, limit: int = 5) -> str:
    """Search specifically inside SQL, XML, PowerShell, and Python code blocks.

    Use this tool when looking for runnable SQL patterns, XML Layout tags, or CLI commands.

    Args:
        query: Technical identifiers or keywords (e.g. 'CREATE TEMP TABLE', 'my.context_info').
        lang: Optional language filter ('sql', 'xml', 'powershell', 'python').
        limit: Maximum number of code snippets to return (1-20).
    """
    samples = _get_indexer().search_code_examples(query=query, lang=lang, limit=limit)
    if not samples:
        return json.dumps(
            {
                "query": query,
                "lang": lang,
                "count": 0,
                "samples": [],
                "hint": "No matching code blocks found. Try removing the lang filter or broadening query.",
            },
            ensure_ascii=False,
            indent=2,
        )
    return json.dumps(
        {"query": query, "lang": lang, "count": len(samples), "samples": samples},
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def get_related(doc_id: str, max_depth: int = 2) -> str:
    """Traverse the knowledge graph ([[wikilinks]], depends_on, related_to) from a document.

    Args:
        doc_id: Full doc_id or unique filename stem (e.g. 'sql_reviewer').
        max_depth: Maximum traversal depth (1 to 4).
    """
    idx = _get_indexer()
    resolved = idx.resolve_doc_id(doc_id)
    if resolved is None:
        return json.dumps(
            {
                "error": f"Document '{doc_id}' not found.",
                "hint": "Call list_catalog() to check valid doc_id values.",
            },
            ensure_ascii=False,
            indent=2,
        )
    neighbors = idx.get_graph_neighbors(doc_id=resolved, max_depth=max_depth)
    return json.dumps(
        {"source_doc": resolved, "count": len(neighbors), "related": neighbors},
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def read_document(doc_id: str) -> str:
    """Read the complete raw Markdown content of a knowledge document or skill.

    Prefer `search_knowledge` + `get_chunk` first to save tokens; use `read_document`
    when full file context is required.

    Args:
        doc_id: Full doc_id or unique filename stem (e.g. 'partition_rules').
    """
    content = _get_indexer().read_document(doc_id=doc_id)
    if content is None:
        return json.dumps(
            {
                "error": f"Document '{doc_id}' not found.",
                "hint": "Call list_catalog() to list available documents.",
            },
            ensure_ascii=False,
            indent=2,
        )
    return content


def _office_error(exc: Exception) -> str:
    return json.dumps(
        {
            "status": "error",
            "error_type": type(exc).__name__,
            "error": str(exc),
        },
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def write_docx(
    file_path: str,
    title: str,
    sections: list[dict[str, Any]],
    overwrite: bool = False,
) -> str:
    """Create a new Word (.docx) document with headings, paragraphs, bullets, tables, and code blocks.

    Args:
        file_path: Destination .docx file path.
        title: Main document title (Heading 0).
        sections: List of section dicts supporting keys: 'heading', 'level' (1-4),
            'paragraphs' (list[str]), 'bullets' (list[str]),
            'table' ({'headers': [...], 'rows': [[...]]}), and 'code' (str).
        overwrite: Set True to overwrite an existing file (default False).
    """
    try:
        res = office_tools.write_docx(
            file_path=file_path,
            title=title,
            sections=sections,
            overwrite=overwrite,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as exc:
        return _office_error(exc)


@mcp.tool()
def update_docx(
    file_path: str,
    replacements: dict[str, str] | None = None,
    append_sections: list[dict[str, Any]] | None = None,
) -> str:
    """Update an existing Word (.docx) file while preserving run formatting.

    Args:
        file_path: Existing .docx file path.
        replacements: Mapping of {old_text: new_text} applied across body paragraphs and tables.
        append_sections: Optional list of new section dicts appended to the end of the document.
    """
    try:
        res = office_tools.update_docx(
            file_path=file_path,
            replacements=replacements,
            append_sections=append_sections,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as exc:
        return _office_error(exc)


@mcp.tool()
def write_xlsx(
    file_path: str,
    sheets: list[dict[str, Any]],
    overwrite: bool = False,
) -> str:
    """Create a new Excel (.xlsx) workbook with styled headers, auto-fit widths, and formulas.

    Args:
        file_path: Destination .xlsx file path.
        sheets: List of sheet dicts: {'name': str, 'headers': [...], 'rows': [[...]]}.
            Strings starting with '=' are written as live Excel formulas.
        overwrite: Set True to overwrite an existing file (default False).
    """
    try:
        res = office_tools.write_xlsx(
            file_path=file_path,
            sheets=sheets,
            overwrite=overwrite,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as exc:
        return _office_error(exc)


@mcp.tool()
def update_xlsx(
    file_path: str,
    sheet_name: str,
    cell_updates: dict[str, Any] | None = None,
    append_rows: list[list[Any]] | None = None,
    create_sheet_if_missing: bool = False,
) -> str:
    """Update cells or append rows in an existing .xlsx workbook without destroying formulas.

    Args:
        file_path: Existing .xlsx file path.
        sheet_name: Target worksheet name.
        cell_updates: Optional mapping like {'B2': 100, 'C5': '=SUM(B2:B4)'}.
        append_rows: Optional list of rows appended after the last row.
        create_sheet_if_missing: Create worksheet if sheet_name does not exist.
    """
    try:
        res = office_tools.update_xlsx(
            file_path=file_path,
            sheet_name=sheet_name,
            cell_updates=cell_updates,
            append_rows=append_rows,
            create_sheet_if_missing=create_sheet_if_missing,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as exc:
        return _office_error(exc)


@mcp.tool()
def write_pptx(
    file_path: str,
    title: str,
    slides: list[dict[str, Any]],
    subtitle: str = "",
    overwrite: bool = False,
) -> str:
    """Create a new 16:9 PowerPoint (.pptx) presentation with bullets, tables, and speaker notes.

    Args:
        file_path: Destination .pptx file path.
        title: Presentation cover title.
        slides: List of slide dicts supporting 'title', 'bullets' (list[str]),
            'table' ({'headers': [...], 'rows': [[...]]}), and 'notes' (str).
        subtitle: Optional cover slide subtitle.
        overwrite: Set True to overwrite an existing file (default False).
    """
    try:
        res = office_tools.write_pptx(
            file_path=file_path,
            title=title,
            slides=slides,
            subtitle=subtitle,
            overwrite=overwrite,
        )
        return json.dumps(res, ensure_ascii=False, indent=2)
    except Exception as exc:
        return _office_error(exc)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run team-brain-mcp server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=os.environ.get("MCP_TRANSPORT", "stdio"),
        help="MCP transport protocol (default: stdio).",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("MCP_HOST", "127.0.0.1"),
        help="Bind host for streamable-http transport (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("MCP_PORT", "8765")),
        help="Bind port for streamable-http transport (default: 8765).",
    )
    parser.add_argument(
        "--data-dir",
        default="",
        help="Override KB_DATA_DIR path containing knowledge_base/ and skills/.",
    )
    parser.add_argument(
        "--db-path",
        default="",
        help="Override KB_DB_PATH SQLite file location (default: <data_dir>/.cache/team_brain.db).",
    )
    parser.add_argument(
        "--sync-interval",
        type=float,
        default=float(os.environ.get("KB_SYNC_INTERVAL", "15")),
        help="Background sync interval in seconds (0 disables background thread; default: 15).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for team-brain-mcp."""
    args = _parse_args(argv)
    if args.data_dir:
        os.environ["KB_DATA_DIR"] = str(Path(args.data_dir).expanduser().resolve())
        reset_default_syncer()
    if args.db_path:
        os.environ["KB_DB_PATH"] = args.db_path

    _ensure_fresh_index(force=True)
    stop_bg = _start_background_sync(args.sync_interval)

    try:
        if args.transport == "streamable-http":
            http_kwargs: dict[str, Any] = {
                "transport": "streamable-http",
                "host": args.host,
                "port": args.port,
                "stateless_http": True,
            }
            if TransportSecuritySettings is not None:
                # Allow direct LAN IP and localhost connections without DNS-rebinding 400 errors.
                http_kwargs["transport_security"] = TransportSecuritySettings(
                    enable_dns_rebinding_protection=False
                )
            mcp.run(**http_kwargs)
        else:
            mcp.run(transport="stdio")
    finally:
        if stop_bg is not None:
            stop_bg.set()
        if _indexer is not None:
            _indexer.close()


if __name__ == "__main__":
    main()
