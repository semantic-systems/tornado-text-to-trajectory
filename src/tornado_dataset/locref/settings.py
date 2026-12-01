"""Versioned configuration of the location reference recognition pipeline.

Every setting of steps 1–8 and of the evaluation protocol lives in one TOML
file (``resources/config.toml`` by default). A run loads it once, records its
SHA-256 beside the outputs, and never reads a setting from anywhere else — so
the frozen release (guide phase 9) is that file plus the prompts and schemas it
names, all under ``resources/``.

This module is deliberately free of project imports beyond the data directory,
so ``locref`` can later be lifted out as a package of its own.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

RESOURCES = Path(__file__).resolve().parent / "resources"
DEFAULT_CONFIG = RESOURCES / "config.toml"
PLACEHOLDER = "PLACEHOLDER"


class ConfigError(ValueError):
    pass


def _data_dir() -> Path:
    try:
        from tornado_dataset import config as project_config
        return project_config.DATA_DIR
    except Exception:                                    # pragma: no cover - standalone use
        return Path(os.environ.get("TORNADO_DATA_DIR", "data")).resolve()


@dataclass
class Settings:
    raw: dict[str, Any]
    path: Path
    sha256: str
    overrides: dict[str, Any] = field(default_factory=dict)

    # ── access ──────────────────────────────────────────────────────────────
    def __getitem__(self, key: str) -> Any:
        return self.raw[key]

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.raw
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def require(self, dotted: str) -> Any:
        """A value that must be set; a placeholder or absence stops the run."""
        value = self.get(dotted)
        if value is None or value == PLACEHOLDER or (isinstance(value, str) and PLACEHOLDER in value):
            raise ConfigError(f"setting {dotted!r} is not set (still {value!r}) in {self.path}")
        return value

    @property
    def version(self) -> str:
        return str(self.raw["version"])

    # ── paths ───────────────────────────────────────────────────────────────
    def dir(self, which: str) -> Path:
        return _data_dir() / self.raw["paths"][which]

    def resource(self, relative: str) -> Path:
        return RESOURCES / relative

    def member_names(self) -> list[str]:
        return list(self.raw.get("members", {}))

    # ── provenance ──────────────────────────────────────────────────────────
    def provenance(self) -> dict[str, Any]:
        # Every prompt, schema, few-shot file and the published-scores table.
        resources = {str(p.relative_to(RESOURCES)): file_sha256(p)
                     for p in sorted(RESOURCES.rglob("*")) if p.is_file() and p.name != "config.toml"}
        return {"config": str(self.path), "config_sha256": self.sha256,
                "overrides": self.overrides, "resources_sha256": resources,
                "version": self.version, "git_sha": git_sha()}

    def with_overrides(self, overrides: dict[str, Any]) -> "Settings":
        """A copy with dotted-key overrides (used by the tuning grids, never by a frozen run)."""
        raw = copy.deepcopy(self.raw)
        for dotted, value in overrides.items():
            node = raw
            parts = dotted.split(".")
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value
        merged = {**self.overrides, **overrides}
        blob = json.dumps(raw, sort_keys=True, default=str).encode()
        return Settings(raw=raw, path=self.path, sha256=hashlib.sha256(blob).hexdigest(),
                        overrides=merged)


def load(path: str | Path | None = None) -> Settings:
    p = Path(path) if path else DEFAULT_CONFIG
    data = p.read_bytes()
    raw = tomllib.loads(data.decode("utf-8"))
    return Settings(raw=raw, path=p.resolve(), sha256=hashlib.sha256(data).hexdigest())


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_sha() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=RESOURCES, capture_output=True,
                             text=True, timeout=10)
        sha = out.stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=RESOURCES.parent,
                               capture_output=True, text=True, timeout=10).stdout.strip()
        return sha + ("-dirty" if dirty else "") if sha else "unknown"
    except Exception:
        return "unknown"
