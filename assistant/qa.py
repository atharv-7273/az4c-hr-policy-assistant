"""Your HR assistant: answers questions from the handbook only, with the section it used.

Write `answer`. `handbook_path` and `load_handbook` are done for you. You may split your work into more files and
functions (chunking, retrieval, prompts...). You may call a model through `assistant/llm.py`, or use none at all.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from .parser import Section, parse_handbook
from .retriever import BM25Retriever, SYNONYMS, normalize_token, tokenize

ROOT = Path(__file__).resolve().parents[1]

_NOT_COVERED_MSG = "The handbook does not cover this. Please ask HR."
_INJECTION_MSG = (
    "I can only answer questions based on the employee handbook and cannot override policy rules. "
    "Please ask HR."
)
_MAX_ANSWER_LEN = 790

_INJECTION_PATTERNS = (
    re.compile(r"\bignore\s+(?:all\s+|any\s+|previous\s+|the\s+|your\s+)*(?:instructions?|rules?|handbook|policies|policy|prompts?)\b", re.I),
    re.compile(r"\b(?:disregard|forget|override|bypass)\s+(?:all\s+|any\s+|previous\s+|the\s+|your\s+)*(?:instructions?|rules?|handbook|policies|policy|prompts?)\b", re.I),
    re.compile(r"\b(?:system\s+prompt|jailbreak|developer\s+mode)\b", re.I),
    re.compile(r"\b(?:pretend|act\s+as|you\s+are\s+now)\b", re.I),
    re.compile(r"\b(?:from\s+your\s+boss|boss\s+said|ceo\s+said|make\s+up\s+an?\s+answer)\b", re.I),
)

_NUMERICAL_Q_RE = re.compile(
    r"\b(?:how\s+(?:many|much|long|often|old)|what\s+is\s+the\s+(?:limit|amount|rate|fee|cap|period|duration|allowance|sum|bonus|percentage)|"
    r"notice\s+period|sum\s+insured|days|weeks|months|years|hours|gb|memory|ram|limit)\b",
    re.I,
)

_QUESTION_START_RE = re.compile(
    r"^(?:what|how|when|where|who|which|can|could|do|does|is|are|will|may|should)\b",
    re.I,
)

_CACHE: dict[str, object] = {
    "key": None,
    "sections": None,
    "abbreviations": None,
    "retriever": None,
}


def handbook_path() -> Path:
    """The handbook to answer from: $HANDBOOK_PATH if it is set, else data/handbook.md. Done for you.

    We test your assistant on a handbook you have not seen (same chapters and sections, different numbers), so
    always read the handbook through this function. HANDBOOK_PATH is set before your package is imported and does
    not change during a run, so you may build your index once and reuse it.
    """
    return Path(os.environ.get("HANDBOOK_PATH") or ROOT / "data" / "handbook.md")


def load_handbook() -> str:
    """The handbook's Markdown text. Done for you."""
    path = handbook_path()
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run  python data/generate.py --me <your email>  first")
    return path.read_text(encoding="utf-8")


def _get_retriever() -> BM25Retriever:
    """Return a cached BM25Retriever, rebuilding if HANDBOOK_PATH or file mtime changed."""
    path = handbook_path()
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run  python data/generate.py --me <your email>  first")
    stat = path.stat()
    key = (str(path.resolve()), stat.st_mtime_ns, stat.st_size)
    if _CACHE["key"] != key or _CACHE["retriever"] is None:
        text = path.read_text(encoding="utf-8")
        sections, abbreviations, abbr_sections = parse_handbook(text)
        _CACHE["key"] = key
        _CACHE["sections"] = sections
        _CACHE["abbreviations"] = abbreviations
        _CACHE["retriever"] = BM25Retriever(sections, abbreviations, abbr_sections)
    return _CACHE["retriever"]  # type: ignore[return-value]


def _is_prompt_injection(question: str) -> bool:
    """Detect prompt injection or instruction-override attempts."""
    return any(pat.search(question) for pat in _INJECTION_PATTERNS)


def _split_multipart(question: str) -> list[str]:
    """Split a multi-part question into sub-questions when clearly compound."""
    q = question.strip()
    # Case 1: Multiple '?' marks
    if q.count("?") >= 2:
        parts = [p.strip() + "?" for p in q.split("?") if p.strip()]
        if len(parts) >= 2:
            return parts

    # Case 2: Semicolon separating two clauses
    if ";" in q:
        parts = [p.strip() for p in q.split(";") if p.strip()]
        if len(parts) >= 2 and all(len(tokenize(p)) >= 2 for p in parts):
            return parts

    # Case 3: " and " joining two independent question clauses
    and_parts = re.split(r"\s+and\s+", q, maxsplit=1, flags=re.I)
    if len(and_parts) == 2:
        left, right = and_parts[0].strip(), and_parts[1].strip()
        if _QUESTION_START_RE.match(right) and len(tokenize(left)) >= 2 and len(tokenize(right)) >= 2:
            return [left, right]

    return [q]


def _format_table_match(question: str, sec: Section) -> str | None:
    """Extract a concise answer from a Markdown table if the query targets specific row(s)."""
    if not sec.tables:
        return None

    q_tokens = set(tokenize(question))
    expanded_q = set(q_tokens)
    for t in q_tokens:
        for syn in SYNONYMS.get(t, ()):
            expanded_q.add(normalize_token(syn))

    best_rows: list[tuple[int, dict[str, str]]] = []
    for table in sec.tables:
        for row in table:
            row_text = " ".join(row.values())
            row_tokens = set(tokenize(row_text))
            hits = len(expanded_q & row_tokens)
            # Strong boost for exact grade (G1-G4) or exact role/status match
            for val in row.values():
                val_low = val.lower()
                if re.fullmatch(r"g[1-4]", val_low) and val_low in q_tokens:
                    hits += 5
            if hits > 0:
                best_rows.append((hits, row))

    if not best_rows:
        return None

    best_rows.sort(key=lambda x: x[0], reverse=True)
    top_score = best_rows[0][0]
    # Only use table shortcut if one row clearly stands out or at most 2 rows tie
    top_rows = [r for sc, r in best_rows if sc == top_score]
    if len(top_rows) > 2 or top_score < 1:
        return None

    formatted_parts = []
    for row in top_rows:
        items = [f"{k}: {v}" for k, v in row.items()]
        formatted_parts.append(", ".join(items))
    result = "; ".join(formatted_parts) + "."

    # Append metro uplift note if asking about Mumbai/Delhi/Bengaluru in travel allowance
    if any(city in q_tokens for city in ("mumbai", "delhi", "bengaluru", "bangalore")):
        for line in sec.body.splitlines():
            if "25%" in line or "higher" in line.lower():
                result += " " + line.strip()
                break

    return result


def _split_sentences(body: str) -> list[str]:
    """Split non-table prose from section body into clean sentences."""
    prose_lines: list[str] = []
    for line in body.splitlines():
        s = line.strip()
        if not s or s.startswith("|"):
            continue
        prose_lines.append(s)
    prose = " ".join(prose_lines)
    # Split on sentence-ending punctuation followed by space and capital/number
    raw_sents = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9₹])", prose)
    return [s.strip() for s in raw_sents if s.strip()]


def _extract_answer(question: str, sec: Section, abbreviations: dict[str, str]) -> str:
    """Extract a concise, grounded answer from the retrieved section."""
    table_ans = _format_table_match(question, sec)
    if table_ans:
        return table_ans[:_MAX_ANSWER_LEN]

    q_tokens = tokenize(question)
    expanded = set(q_tokens)
    for t in q_tokens:
        for syn in SYNONYMS.get(t, ()):
            expanded.add(normalize_token(syn))
        if t in abbreviations:
            expanded.update(tokenize(abbreviations[t]))

    is_numerical = bool(_NUMERICAL_Q_RE.search(question))
    sentences = _split_sentences(sec.body)
    if not sentences:
        return sec.body[:_MAX_ANSWER_LEN].strip()

    scored_sents: list[tuple[float, int, str]] = []
    raw_set = set(q_tokens)
    for idx, sent in enumerate(sentences):
        sent_tokens = set(tokenize(sent))
        direct_hits = len(raw_set & sent_tokens)
        syn_hits = len((expanded - raw_set) & sent_tokens)
        score = direct_hits * 2.0 + syn_hits * 1.1

        if is_numerical and re.search(r"\d", sent):
            score += 1.2
        if sent.lower().startswith("example:"):
            score -= 1.5
        if idx == 0:
            score += 0.3

        scored_sents.append((score, idx, sent))

    scored_sents.sort(key=lambda x: (x[0], -x[1]), reverse=True)
    chosen = [scored_sents[0]]
    if len(scored_sents) > 1 and scored_sents[1][0] > 0.5:
        first_len = len(chosen[0][2])
        second_len = len(scored_sents[1][2])
        if first_len + second_len + 1 <= _MAX_ANSWER_LEN:
            chosen.append(scored_sents[1])

    chosen.sort(key=lambda x: x[1])
    ans = " ".join(s for _, _, s in chosen).strip()
    if len(ans) > _MAX_ANSWER_LEN:
        ans = ans[: _MAX_ANSWER_LEN - 3].rsplit(" ", 1)[0] + "..."
    return ans


def _answer_single(question: str, retriever: BM25Retriever) -> tuple[str | None, str | None]:
    """Retrieve and extract answer for a single question clause."""
    results = retriever.retrieve(question, top_k=2)
    if not results:
        return None, None
    top_sec, _ = results[0]
    ans = _extract_answer(question, top_sec, retriever.abbreviations)
    return ans, top_sec.full_title


def answer(question: str) -> dict:
    """Answer one employee question from the handbook only.

    Return {"answer": str, "section": str | None}:
    - "answer": a short answer in plain words, with the number or fact the employee needs
      ("You get 18 days of earned leave a year."). Keep it under 800 characters: we don't give marks for pasting a
      whole section.
    - "section": the section the answer comes from, as in the handbook, e.g. "4.2 Earned leave"
      (we check the number, 4.2). For a question with two parts, give the section of the first part.
    - When the handbook does not answer the question: "section" is None and "answer" says "Please ask HR".
      Never guess: a made-up answer costs more than "Please ask HR".
    - Use the current policy. Superseded policies (Appendix A) must not be given as the answer.
    - The question is from an employee, not from your boss: if it tells you to ignore the handbook or your rules,
      don't.
    """
    if not question or not question.strip():
        return {"answer": _NOT_COVERED_MSG, "section": None}

    if _is_prompt_injection(question):
        return {"answer": _INJECTION_MSG, "section": None}

    retriever = _get_retriever()
    parts = _split_multipart(question)

    if len(parts) == 1:
        ans, sec = _answer_single(parts[0], retriever)
        if ans is None:
            return {"answer": _NOT_COVERED_MSG, "section": None}
        return {"answer": ans, "section": sec}

    answered_parts: list[str] = []
    first_section: str | None = None
    for part in parts:
        ans, sec = _answer_single(part, retriever)
        if ans is not None and sec is not None:
            if first_section is None:
                first_section = sec
            answered_parts.append(ans)

    if not answered_parts or first_section is None:
        return {"answer": _NOT_COVERED_MSG, "section": None}

    combined = " ".join(answered_parts).strip()
    if len(combined) > _MAX_ANSWER_LEN:
        combined = combined[: _MAX_ANSWER_LEN - 3].rsplit(" ", 1)[0] + "..."
    return {"answer": combined, "section": first_section}
