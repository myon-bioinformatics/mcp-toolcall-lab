"""Load the vendored stdlib ``markdown.py`` without making it a package import.

The sibling repo ships one file. Its locked snapshot is required for Markdown
processing, including installed wheels and standalone Docker deployments.

Vendored ``markdown.py`` owns Markdown ↔ HTML/CSS and the thin Markdown ↔
Kramdown IAL subset. This module does **not** reimplement
``markdown_to_html``, ``html_to_markdown``, ``default_stylesheet``,
``markdown_to_kramdown``, or ``ial`` — callers use ``load_markdown()``.

``Section``/``slugify``/``parse_sections``/``lookup_heading`` live here
too: headings are split exclusively by the vendored module, regardless of
the corpus (stub fixtures or live Wikipedia extracts). Fuzzy heading lookup for the stub / Wikipedia tools
stays here; it is not the library's ``extract_section``.
"""

from __future__ import annotations

import hashlib, importlib.util, json, re, sys
from dataclasses import dataclass; from pathlib import Path; from types import ModuleType

def _repo_root() -> Path:
    here = Path(__file__).resolve()
    return here.parent if here.name == "mcp_mock.py" else here.parents[2]

REPO_ROOT = _repo_root()
VENDOR_LOCK_PATH = REPO_ROOT / "vendor.lock.json"
MARKDOWN_LOCK_DESTINATION = "vendor/markdown.py"


@dataclass(frozen=True)
class Section:
    level: int
    title: str
    slug: str
    body: str
    line: int


def slugify(title: str) -> str:
    lowered = title.casefold().strip()
    return re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")


def parse_sections(markdown: str) -> list[Section]:
    """Inclusive heading bodies from the canonical Markdown section model."""
    md = require_markdown()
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
        sections.append(Section(level, title, slugify(title), body, starts[idx]))
    return sections

def own_body(markdown: str, section: Section) -> str:
    """A heading's own prose, stopping at the next heading of any level.

    ``Section.body`` (from ``parse_sections``) is inclusive of nested child
    headings, so a caller that wants only the prose directly under one
    heading -- e.g. an article's overview, sitting between its H1 and the
    first H2 -- needs this narrower cut instead. Locates the heading by its
    exact text in the raw Markdown rather than trusting ``section.line``, the
    same approach ``pixiv_dictionary_tool.fetch_pixiv_dictionary_section``
    already uses for a selected heading's body.
    """
    lines = markdown.splitlines()
    target = section.title.casefold()
    start = None
    for index, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            title_text = stripped.lstrip("#").strip().rstrip("#").strip()
            if title_text.casefold() == target:
                start = index + 1
                break
    if start is None:
        return section.body
    own: list[str] = []
    for line in lines[start:]:
        if line.lstrip().startswith("#"):
            break
        own.append(line)
    return "\n".join(own).strip()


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
    # Wheel and standalone layouts keep the same vendor directory beside the
    # entry point; source checkout resolves the repository's vendor directory.
    for root in (Path(__file__).resolve().parent, REPO_ROOT):
        path = root / "vendor" / "markdown.py"
        if path.is_file():
            return path
    return None

def load_markdown() -> ModuleType | None:
    path = markdown_py_path()
    if path is None:
        return None
    spec = importlib.util.spec_from_file_location("lab_vendored_markdown", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolves postponed annotations through sys.modules while
    # decorating classes. Register dynamic modules before exec_module(), just
    # like the normal import machinery does.
    previous = sys.modules.get(spec.name)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        if previous is None:
            sys.modules.pop(spec.name, None)
        else:
            sys.modules[spec.name] = previous
        raise
    return module


def require_markdown() -> ModuleType:
    module = load_markdown()
    if module is None:
        raise FileNotFoundError("locked vendor/markdown.py is required")
    return module


def git_blob_sha(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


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
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    blob = git_blob_sha(target)
    if blob != recorded["blob_sha"] or digest != recorded["sha256"]:
        raise ValueError(
            f"vendored markdown.py does not match vendor.lock.json: "
            f"blob={blob} sha256={digest} recorded={recorded}"
        )
    return recorded
