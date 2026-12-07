"""Adapt the locked markdown.py's sections to MCP corpus records.

Markdown parsing and rendering have one owner: the vendored markdown.py.
The lab retains only corpus-specific inclusive section and fuzzy lookup policy.
"""

from __future__ import annotations

import hashlib, json, re
from dataclasses import dataclass; from pathlib import Path; from types import ModuleType

from .vendor_support import REPO_ROOT, load_cli_args

VENDOR_LOCK_PATH = REPO_ROOT / "vendor.lock.json"
MARKDOWN_LOCK_DESTINATION = "vendor/markdown.py"

@dataclass(frozen=True)
class Section:
    level: int
    title: str
    slug: str
    body: str
    direct_body: str
    line: int


def slugify(title: str) -> str:
    lowered = title.casefold().strip()
    return re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")


def parse_sections(markdown: str) -> list[Section]:
    """Inclusive and direct heading bodies from one canonical Markdown split."""
    md = load_markdown()
    if md is None:
        raise FileNotFoundError("vendor/markdown.py is required to parse sections")
    parts = list(md.split_sections(markdown))
    levels = [int(part.get("level") or 0) for part in parts]
    titles = [str(part.get("title") or "") for part in parts]
    raws = [str(part.get("content") or "") for part in parts]

    starts: list[int] = []
    line = 1
    for raw in raws:
        starts.append(line)
        line += raw.count("\n") or 1

    sections: list[Section] = []
    for idx, (level, title) in enumerate(zip(levels, titles)):
        if level <= 0 or not title:
            continue
        end = idx + 1
        while end < len(parts) and not (levels[end] > 0 and levels[end] <= level):
            end += 1
        body_lines = "".join(raws[idx:end]).splitlines()
        body = "\n".join(body_lines[1:]).strip()
        direct_body = "\n".join(raws[idx].splitlines()[1:]).strip()
        sections.append(Section(level, title, slugify(title), body, direct_body, starts[idx]))
    return sections


def lookup_heading(query: str, sections: list[Section], *, fuzzy: bool = True) -> Section | None:
    needle = query.strip()
    if needle.startswith("#"):
        needle = needle.lstrip("#").strip()
    if not needle:
        return None
    slug = slugify(needle)
    folded = needle.casefold()
    for section in sections:
        if section.title == needle or section.title.casefold() == folded or (slug and section.slug == slug):
            return section
    if not fuzzy:
        return None
    for section in sections:
        title = section.title.casefold()
        if title.startswith(folded) or folded.startswith(title) or folded in title:
            return section
    return None


def markdown_py_path() -> Path | None:
    path = REPO_ROOT / MARKDOWN_LOCK_DESTINATION
    return path if path.is_file() else None


def load_markdown() -> ModuleType | None:
    path = markdown_py_path()
    if path is None:
        return None
    return load_cli_args().load_vendored("lab_vendored_markdown", path)


def _markdown_lock_entry() -> dict[str, str]:
    lock = json.loads(VENDOR_LOCK_PATH.read_text(encoding="utf-8"))
    return next(entry for entry in lock["files"] if entry["destination"] == MARKDOWN_LOCK_DESTINATION)


def load_provenance() -> dict[str, str]:
    entry = _markdown_lock_entry()
    return {
        "commit": entry["commit"],
        "blob_sha": entry["blob_sha"],
        "sha256": entry["sha256"],
    }


def assert_markdown_provenance(path: Path | None = None) -> dict[str, str]:
    """Fail if the vendored file drifted from vendor.lock.json."""
    recorded = load_provenance()
    target = path or markdown_py_path()
    if target is None:
        raise FileNotFoundError("vendor/markdown.py is missing")
    data = target.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    if blob != recorded["blob_sha"] or digest != recorded["sha256"]:
        raise ValueError(
            f"vendored markdown.py does not match vendor.lock.json: "
            f"blob={blob} sha256={digest} recorded={recorded}"
        )
    return recorded
