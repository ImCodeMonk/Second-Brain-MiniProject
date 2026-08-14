"""Shared Capture / WikiNote types and YAML frontmatter IO (single parser)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import yaml

CaptureType = Literal["note", "link", "file"]
ParaCategory = Literal["projects", "areas", "resources", "archives"]

_FRONTMATTER_DELIM = "---"


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter. Returns (meta, body). Body may be empty."""
    stripped = text.lstrip("\ufeff")
    if not stripped.startswith(_FRONTMATTER_DELIM):
        return {}, stripped
    rest = stripped[len(_FRONTMATTER_DELIM) :].lstrip("\n")
    end = rest.find(f"\n{_FRONTMATTER_DELIM}")
    if end == -1:
        raise ValueError("Missing closing frontmatter delimiter")
    raw_yaml = rest[:end]
    body = rest[end + len(f"\n{_FRONTMATTER_DELIM}") :].lstrip("\n")
    meta = yaml.safe_load(raw_yaml) or {}
    if not isinstance(meta, dict):
        raise ValueError("Frontmatter must be a YAML mapping")
    return meta, body


def dump_markdown(meta: dict[str, Any], body: str) -> str:
    dumped = yaml.safe_dump(
        meta,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    ).rstrip()
    body = body.rstrip() + ("\n" if body.strip() else "")
    return f"{_FRONTMATTER_DELIM}\n{dumped}\n{_FRONTMATTER_DELIM}\n\n{body}"


def _parse_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass
class Capture:
    id: UUID
    captured_at: datetime
    type: CaptureType
    body: str = ""
    source: str = "cli"
    url: str | None = None
    original_filename: str | None = None
    path: Path | None = None

    def to_meta(self) -> dict[str, Any]:
        meta: dict[str, Any] = {
            "id": str(self.id),
            "captured_at": self.captured_at.isoformat(),
            "type": self.type,
            "source": self.source,
        }
        if self.original_filename:
            meta["original_filename"] = self.original_filename
        if self.url:
            meta["url"] = self.url
        return meta

    def to_markdown(self) -> str:
        return dump_markdown(self.to_meta(), self.body)

    @classmethod
    def from_markdown(cls, text: str, path: Path | None = None) -> Capture:
        meta, body = split_frontmatter(text)
        return cls(
            id=_parse_uuid(meta["id"]),
            captured_at=_parse_dt(meta["captured_at"]),
            type=meta["type"],
            body=body,
            source=str(meta.get("source", "cli")),
            url=meta.get("url"),
            original_filename=meta.get("original_filename"),
            path=path,
        )

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_markdown(), encoding="utf-8")
        self.path = path
        return path

    @classmethod
    def read(cls, path: Path) -> Capture:
        return cls.from_markdown(path.read_text(encoding="utf-8"), path=path)


@dataclass
class WikiNote:
    id: UUID
    raw_id: UUID
    raw_path: str
    title: str
    category: ParaCategory
    tags: list[str] = field(default_factory=list)
    summary: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None
    links: list[str] = field(default_factory=list)
    embedding_model: str | None = None
    body: str = ""
    path: Path | None = None

    def to_meta(self) -> dict[str, Any]:
        meta: dict[str, Any] = {
            "id": str(self.id),
            "raw_id": str(self.raw_id),
            "raw_path": self.raw_path,
            "title": self.title,
            "category": self.category,
            "tags": list(self.tags),
            "summary": self.summary,
            "links": list(self.links),
        }
        if self.created_at:
            meta["created_at"] = self.created_at.isoformat()
        if self.updated_at:
            meta["updated_at"] = self.updated_at.isoformat()
        if self.embedding_model:
            meta["embedding_model"] = self.embedding_model
        return meta

    def to_markdown(self) -> str:
        return dump_markdown(self.to_meta(), self.body)

    @classmethod
    def from_markdown(cls, text: str, path: Path | None = None) -> WikiNote:
        meta, body = split_frontmatter(text)
        tags = meta.get("tags") or []
        links = meta.get("links") or []
        if isinstance(tags, str):
            tags = [tags]
        if isinstance(links, str):
            links = [links]
        return cls(
            id=_parse_uuid(meta["id"]),
            raw_id=_parse_uuid(meta.get("raw_id", meta["id"])),
            raw_path=str(meta.get("raw_path", "")),
            title=str(meta.get("title", "")),
            category=meta["category"],
            tags=list(tags),
            summary=str(meta.get("summary", "")),
            created_at=_parse_dt(meta["created_at"]) if meta.get("created_at") else None,
            updated_at=_parse_dt(meta["updated_at"]) if meta.get("updated_at") else None,
            links=[str(x) for x in links],
            embedding_model=meta.get("embedding_model"),
            body=body,
            path=path,
        )

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_markdown(), encoding="utf-8")
        self.path = path
        return path

    @classmethod
    def read(cls, path: Path) -> WikiNote:
        return cls.from_markdown(path.read_text(encoding="utf-8"), path=path)
