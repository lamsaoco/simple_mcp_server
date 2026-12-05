"""Synchronization manager for local/LAN shared directories and optional private Git repos."""

from __future__ import annotations

import hashlib
import os
import subprocess
import time
from pathlib import Path

DATA_SUBDIRS = ("knowledge_base", "skills")


def compute_dir_hash(directory: Path) -> str:
    """Compute a deterministic MD5 hash across all Markdown files in knowledge_base/ and skills/."""
    hasher = hashlib.md5()
    md_files: list[Path] = []
    for sub in DATA_SUBDIRS:
        sub_path = directory / sub
        if sub_path.is_dir():
            md_files.extend(sub_path.rglob("*.md"))

    entries: list[tuple[str, int, int]] = []
    for file_path in md_files:
        try:
            stat = file_path.stat()
        except OSError:
            continue
        rel = file_path.relative_to(directory).as_posix()
        entries.append((rel, stat.st_mtime_ns, stat.st_size))

    for rel, mtime_ns, size in sorted(entries):
        hasher.update(f"{rel}:{mtime_ns}:{size}\n".encode("utf-8"))
    return hasher.hexdigest()


class DataSyncer:
    """Resolve and monitor the active knowledge_base/ and skills/ data directory."""

    def __init__(
        self,
        data_dir: Path | None = None,
        repo_url: str | None = None,
        cache_dir: Path | None = None,
        cooldown_seconds: float | None = None,
    ) -> None:
        env_data_dir = os.environ.get("KB_DATA_DIR", "").strip()
        env_repo_url = os.environ.get("KB_REPO_URL", "").strip()
        env_cache_dir = os.environ.get("KB_CACHE_DIR", "").strip()
        env_cooldown = os.environ.get("KB_SYNC_COOLDOWN", "").strip()

        self.explicit_data_dir: Path | None = (
            data_dir.expanduser().resolve()
            if data_dir is not None
            else (Path(env_data_dir).expanduser().resolve() if env_data_dir else None)
        )
        self.repo_url: str = repo_url if repo_url is not None else env_repo_url
        self.cache_dir: Path = (
            cache_dir.expanduser().resolve()
            if cache_dir is not None
            else (
                Path(env_cache_dir).expanduser().resolve()
                if env_cache_dir
                else Path.home() / ".cache" / "team-brain-mcp"
            )
        )
        if cooldown_seconds is not None:
            self.cooldown_seconds = cooldown_seconds
        elif env_cooldown:
            try:
                self.cooldown_seconds = float(env_cooldown)
            except ValueError:
                self.cooldown_seconds = 5.0
        else:
            self.cooldown_seconds = 5.0

        self.default_local_dir: Path = Path(__file__).resolve().parents[2]
        self.last_sync_ts: float = 0.0
        self.last_hash: str | None = None
        self.active_dir: Path = self._initial_active_dir()

    def _initial_active_dir(self) -> Path:
        if self.explicit_data_dir is not None:
            return self.explicit_data_dir
        if self.repo_url:
            return self.cache_dir
        return self.default_local_dir

    def _sync_git_repo(self) -> None:
        """Clone or fast-forward pull from a private Git repository without crashing offline."""
        try:
            if not (self.cache_dir / ".git").exists():
                self.cache_dir.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    ["git", "clone", "--depth", "1", self.repo_url, str(self.cache_dir)],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            else:
                subprocess.run(
                    ["git", "-C", str(self.cache_dir), "pull", "--ff-only"],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
        except (OSError, subprocess.SubprocessError):
            # Fall back gracefully to cached files when offline or git is unavailable.
            pass

    def sync(self, force: bool = False) -> tuple[Path, bool]:
        """Check for file updates (respecting cooldown) and return (active_data_dir, has_changed)."""
        now = time.monotonic()
        if not force and self.last_hash is not None and (now - self.last_sync_ts) < self.cooldown_seconds:
            return self.active_dir, False

        self.last_sync_ts = now

        if self.explicit_data_dir is not None:
            self.active_dir = self.explicit_data_dir
        elif self.repo_url:
            self._sync_git_repo()
            if any((self.cache_dir / sub).is_dir() for sub in DATA_SUBDIRS):
                self.active_dir = self.cache_dir
            else:
                self.active_dir = self.default_local_dir
        else:
            self.active_dir = self.default_local_dir

        current_hash = compute_dir_hash(self.active_dir)
        has_changed = self.last_hash is None or current_hash != self.last_hash
        self.last_hash = current_hash
        return self.active_dir, has_changed


_default_syncer: DataSyncer | None = None


def get_default_syncer() -> DataSyncer:
    """Return the singleton DataSyncer configured from environment variables."""
    global _default_syncer
    if _default_syncer is None:
        _default_syncer = DataSyncer()
    return _default_syncer


def reset_default_syncer() -> None:
    """Reset the singleton DataSyncer (primarily for tests or CLI overrides)."""
    global _default_syncer
    _default_syncer = None


def sync_repo(force: bool = False) -> tuple[Path, bool]:
    """Synchronize the active data directory and report whether Markdown contents changed."""
    return get_default_syncer().sync(force=force)
