"""Markdown handbook parser and section-based chunker."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Section:
    """A single numbered section (or chapter summary) from the employee handbook."""

    number: str
    title: str
    full_title: str
    chapter: str
    body: str
    is_superseded: bool = False
    tables: list[list[dict[str, str]]] = field(default_factory=list)


_CHAPTER_RE = re.compile(r"^##\s+(.+?)\s*$")
_SECTION_RE = re.compile(r"^###\s+(([A-Z]\.\d+|\d+\.\d+)\s+(.+?))\s*$")
_ABBREV_RE = re.compile(r"^-\s+([A-Za-z0-9&/]+):\s+(.+?)(?:\s*\((\d+\.\d+)\))?\.?\s*$")


def _parse_markdown_tables(text: str) -> list[list[dict[str, str]]]:
    """Extract Markdown tables from a section body as lists of row dicts."""
    tables: list[list[dict[str, str]]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s\-:|]+\|$", lines[i + 1].strip()):
            headers = [cell.strip() for cell in line.strip("|").split("|")]
            i += 2
            rows: list[dict[str, str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [cell.strip() for cell in lines[i].strip().strip("|").split("|")]
                if len(cells) == len(headers):
                    rows.append(dict(zip(headers, cells)))
                i += 1
            if rows:
                tables.append(rows)
            continue
        i += 1
    return tables


def parse_handbook(markdown_text: str) -> tuple[list[Section], dict[str, str], dict[str, str]]:
    """Parse handbook Markdown into active/superseded sections, abbreviations, and section refs.

    Skips the Table of Contents (`## Contents`) and tags all sections under
    `Appendix A` as `is_superseded=True`.
    """
    sections: list[Section] = []
    abbreviations: dict[str, str] = {}
    abbr_sections: dict[str, str] = {}

    current_chapter = ""
    in_toc = False
    in_appendix_a = False

    cur_num: str | None = None
    cur_title: str = ""
    cur_full_title: str = ""
    cur_lines: list[str] = []

    def flush_section() -> None:
        nonlocal cur_num, cur_title, cur_full_title, cur_lines
        if cur_num is not None:
            body = "\n".join(cur_lines).strip()
            sections.append(
                Section(
                    number=cur_num,
                    title=cur_title,
                    full_title=cur_full_title,
                    chapter=current_chapter,
                    body=body,
                    is_superseded=in_appendix_a or cur_num.startswith("A."),
                    tables=_parse_markdown_tables(body),
                )
            )
            if cur_num.startswith("B."):
                for line in cur_lines:
                    m = _ABBREV_RE.match(line.strip())
                    if m:
                        abbr, expansion = m.group(1).lower(), m.group(2).strip().lower()
                        abbreviations[abbr] = expansion
                        if m.group(3):
                            abbr_sections[abbr] = m.group(3).strip()
        cur_num = None
        cur_title = ""
        cur_full_title = ""
        cur_lines = []

    for raw_line in markdown_text.splitlines():
        chap_match = _CHAPTER_RE.match(raw_line)
        if chap_match:
            flush_section()
            chap_name = chap_match.group(1).strip()
            in_toc = chap_name.lower() == "contents"
            in_appendix_a = chap_name.lower().startswith("appendix a")
            current_chapter = chap_name
            continue

        if in_toc:
            continue

        sec_match = _SECTION_RE.match(raw_line)
        if sec_match:
            flush_section()
            cur_full_title = sec_match.group(1).strip()
            cur_num = sec_match.group(2).strip()
            cur_title = sec_match.group(3).strip()
            cur_lines = []
            continue

        if cur_num is not None:
            cur_lines.append(raw_line)

    flush_section()
    return sections, abbreviations, abbr_sections
