"""BM25 keyword retrieval with synonym expansion and support-thresholding."""
from __future__ import annotations

import math
import re
from collections import Counter

from .parser import Section

STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can", "could",
        "did", "do", "does", "for", "from", "get", "give", "got", "had", "has", "have",
        "he", "her", "here", "him", "his", "how", "i", "if", "in", "into", "is", "it",
        "its", "may", "me", "might", "my", "no", "not", "of", "on", "or", "our", "out",
        "please", "say", "shall", "she", "should", "so", "some", "take", "tell", "than",
        "that", "the", "their", "them", "then", "there", "these", "they", "this", "to",
        "us", "was", "we", "were", "what", "when", "where", "which", "who", "whom",
        "whose", "why", "will", "with", "would", "you", "your",
    }
)

# Words too generic in an HR handbook to prove topic relevance by themselves.
GENERIC_HR_WORDS = frozenset(
    {
        "allow", "allowed", "allowance", "amount", "apply", "company", "cover", "covered",
        "day", "days", "employee", "employees", "handbook", "hr", "limit", "long", "many",
        "month", "months", "much", "need", "number", "office", "pay", "paid", "per",
        "policy", "policies", "provide", "provided", "receive", "rule", "rules",
        "section", "tarangini", "time", "week", "weeks", "work", "working", "year", "years",
    }
)

# Synonym groups: if a query contains a key, we expand with its mapped terms.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "ram": ("memory", "gb", "laptop"),
    "memory": ("ram", "gb", "laptop"),
    "specs": ("memory", "gb", "laptop"),
    "wfh": ("work", "from", "home", "hybrid"),
    "remote": ("work", "from", "home", "hybrid", "remotely"),
    "telecommute": ("work", "from", "home", "hybrid"),
    "pto": ("earned", "leave", "casual"),
    "vacation": ("earned", "leave"),
    "holiday": ("holidays", "public", "floating"),
    "sick": ("sick", "leave", "ill", "illness", "medical"),
    "ill": ("sick", "leave", "illness", "medical"),
    "illness": ("sick", "leave", "medical"),
    "doctor": ("medical", "certificate", "sick"),
    "resign": ("resignation", "notice", "period", "leaving"),
    "resignation": ("notice", "period", "leaving"),
    "quit": ("resign", "resignation", "notice", "period"),
    "termination": ("notice", "period", "leaving"),
    "exit": ("leaving", "exit", "interview", "notice", "settlement"),
    "fnf": ("full", "final", "settlement"),
    "salary": ("pay", "payroll", "ctc", "basic", "settlement"),
    "compensation": ("salary", "ctc", "pay"),
    "ctc": ("salary", "annual", "fixed"),
    "payday": ("salary", "payment", "last", "working", "day"),
    "hotel": ("hotel", "limit", "night", "travel", "domestic"),
    "lodging": ("hotel", "limit", "night", "travel"),
    "accommodation": ("hotel", "limit", "night", "travel"),
    "diem": ("daily", "allowance"),
    "da": ("daily", "allowance"),
    "food": ("daily", "allowance", "meal", "meals", "pantry"),
    "meal": ("meals", "client", "daily", "allowance"),
    "flight": ("class", "travel", "air", "km"),
    "air": ("flight", "economy", "travel"),
    "train": ("class", "travel", "rail"),
    "cab": ("local", "travel", "taxi"),
    "taxi": ("local", "travel", "cab"),
    "commute": ("getting", "work", "travel"),
    "parent": ("parents", "mother", "father", "in-law"),
    "parents": ("parent", "parents-in-law", "mother", "father"),
    "mother": ("parents", "maternity"),
    "father": ("parents", "paternity"),
    "mum": ("parents",),
    "mom": ("parents",),
    "dad": ("parents",),
    "kid": ("child", "children"),
    "kids": ("child", "children"),
    "baby": ("child", "maternity", "paternity"),
    "newborn": ("child", "maternity", "paternity"),
    "wedding": ("marriage", "leave"),
    "marry": ("marriage", "leave"),
    "funeral": ("bereavement", "leave"),
    "death": ("bereavement", "accident"),
    "died": ("bereavement",),
    "probation": ("probation", "confirmed"),
    "trial": ("probation",),
    "wifi": ("internet", "home", "allowance"),
    "broadband": ("internet", "home", "allowance"),
    "internet": ("wifi", "home", "allowance"),
    "phone": ("mobile", "phone", "allowance"),
    "cell": ("mobile", "phone"),
    "mobile": ("phone", "allowance"),
    "upskilling": ("learning", "certifications", "training"),
    "certification": ("learning", "certifications"),
    "course": ("learning", "certifications", "training"),
    "training": ("learning", "mandatory", "hours"),
    "refer": ("referral", "bonus"),
    "referral": ("bonus", "refer"),
    "harassment": ("internal", "committee", "posh", "complaint"),
    "posh": ("harassment", "internal", "committee"),
    "dress": ("dress", "code", "attire"),
    "attire": ("dress", "code"),
    "clothes": ("dress", "code"),
    "clothing": ("dress", "code"),
    "pf": ("provident", "fund", "gratuity"),
    "gratuity": ("provident", "fund"),
    "tax": ("income", "tax", "declarations"),
    "appraisal": ("performance", "reviews"),
    "review": ("performance", "reviews"),
    "promotion": ("performance", "reviews", "internal", "job"),
    "visa": ("visa", "letters", "international"),
    "laptop": ("laptop", "memory", "replacement", "it"),
    "computer": ("laptop", "it"),
    "stolen": ("lost", "stolen", "damaged", "laptop"),
    "lost": ("stolen", "damaged", "laptop", "id"),
    "damaged": ("lost", "stolen", "laptop"),
    "insurance": ("health", "life", "accident", "sum", "insured"),
    "insured": ("insurance", "sum", "health", "parents"),
    "hospital": ("health", "insurance", "claim"),
    "checkup": ("health", "check-up", "annual"),
    "counseling": ("employee", "assistance", "programme", "eap"),
    "counselling": ("employee", "assistance", "programme", "eap"),
    "mental": ("employee", "assistance", "programme", "eap"),
    "eap": ("employee", "assistance", "programme"),
    "gift": ("gifts", "hospitality"),
    "bribe": ("gifts", "hospitality", "conflict"),
    "moonlighting": ("conflicts", "interest", "outside", "work"),
    "freelance": ("conflicts", "interest", "outside", "work"),
    "overtime": ("weekend", "work", "compensatory", "night"),
    "weekend": ("compensatory", "off", "comp-off"),
    "compoff": ("compensatory", "off"),
    "comp-off": ("compensatory", "off"),
    "cl": ("casual", "leave"),
    "el": ("earned", "leave"),
    "sl": ("sick", "leave"),
    "lwp": ("leave", "without", "pay"),
}

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")


def normalize_token(token: str) -> str:
    """Lightweight stemming/normalization for English HR terms."""
    t = token.lower().strip(".-")
    if not t or t.isdigit():
        return t
    # Normalize British/American spelling variants
    t = t.replace("travelling", "travel").replace("traveling", "travel")
    t = t.replace("cancelling", "cancel").replace("canceling", "cancel")
    t = t.replace("programme", "program")
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 4 and t.endswith("ing"):
        base = t[:-3]
        if len(base) >= 3 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if len(t) > 4 and t.endswith("ed") and not t.endswith("eed"):
        base = t[:-2]
        if len(base) >= 3 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def tokenize(text: str, remove_stopwords: bool = True) -> list[str]:
    """Tokenize text into normalized words."""
    raw = _TOKEN_RE.findall(text.lower().replace("₹", " ").replace(",", ""))
    tokens: list[str] = []
    for tok in raw:
        if remove_stopwords and tok in STOPWORDS:
            continue
        norm = normalize_token(tok)
        if norm and (not remove_stopwords or norm not in STOPWORDS):
            tokens.append(norm)
    return tokens


def expand_query_tokens(
    tokens: list[str], abbreviations: dict[str, str] | None = None
) -> list[str]:
    """Expand normalized query tokens with synonyms and handbook abbreviations."""
    expanded = list(tokens)
    seen = set(tokens)
    for tok in tokens:
        for syn in SYNONYMS.get(tok, ()):
            ns = normalize_token(syn)
            if ns and ns not in STOPWORDS and ns not in seen:
                expanded.append(ns)
                seen.add(ns)
        if abbreviations and tok in abbreviations:
            for part in tokenize(abbreviations[tok]):
                if part not in seen:
                    expanded.append(part)
                    seen.add(part)
    return expanded


class BM25Retriever:
    """Okapi BM25 retriever over active handbook sections."""

    def __init__(
        self,
        sections: list[Section],
        abbreviations: dict[str, str] | None = None,
        abbr_sections: dict[str, str] | None = None,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.sections = [s for s in sections if not s.is_superseded and not s.number.startswith("B.")]
        self.abbreviations = abbreviations or {}
        self.abbr_sections = abbr_sections or {}
        self.k1 = k1
        self.b = b

        self._doc_tokens: list[list[str]] = []
        self._doc_tf: list[Counter[str]] = []
        self._title_tokens: list[set[str]] = []
        self._doc_bigrams: list[set[tuple[str, str]]] = []
        self._df: Counter[str] = Counter()

        for sec in self.sections:
            title_toks = tokenize(f"{sec.full_title} {sec.chapter}")
            body_toks = tokenize(sec.body)
            # Weight title tokens in document representation
            combined = title_toks + title_toks + body_toks
            self._doc_tokens.append(combined)
            tf = Counter(combined)
            self._doc_tf.append(tf)
            self._title_tokens.append(set(title_toks))
            all_toks = title_toks + body_toks
            self._doc_bigrams.append(
                {(all_toks[i], all_toks[i + 1]) for i in range(len(all_toks) - 1)}
            )
            for term in tf:
                self._df[term] += 1

        n_docs = len(self.sections)
        self._avgdl = sum(len(d) for d in self._doc_tokens) / max(n_docs, 1)
        self._idf: dict[str, float] = {
            term: math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
            for term, df in self._df.items()
        }

    def retrieve(self, query: str, top_k: int = 3) -> list[tuple[Section, float]]:
        """Return top_k (Section, score) pairs, or empty list if unsupported."""
        raw_tokens = tokenize(query)
        if not raw_tokens:
            return []

        expanded = expand_query_tokens(raw_tokens, self.abbreviations)
        explicit_sec = re.search(r"\b(\d+\.\d+)\b", query)
        explicit_num = explicit_sec.group(1) if explicit_sec else None

        scored: list[tuple[int, float]] = []
        for idx, sec in enumerate(self.sections):
            tf = self._doc_tf[idx]
            dl = len(self._doc_tokens[idx])
            score = 0.0

            # Direct query tokens get weight 1.0; expanded synonyms get 0.65
            raw_set = set(raw_tokens)
            for term in expanded:
                if term not in tf:
                    continue
                freq = tf[term]
                idf = self._idf.get(term, 0.0)
                tf_norm = (freq * (self.k1 + 1.0)) / (
                    freq + self.k1 * (1.0 - self.b + self.b * (dl / self._avgdl))
                )
                weight = 1.0 if term in raw_set else 0.65
                score += weight * idf * tf_norm

            # Title overlap boost (stronger for non-generic terms and exact title match)
            title_hits = sum(1 for t in raw_set if t in self._title_tokens[idx] and t not in GENERIC_HR_WORDS)
            generic_title_hits = sum(1 for t in raw_set if t in self._title_tokens[idx] and t in GENERIC_HR_WORDS)
            if title_hits:
                score += 2.5 * title_hits
            if generic_title_hits:
                score += 0.5 * generic_title_hits
            sec_title_norm = set(tokenize(sec.title))
            if sec_title_norm and sec_title_norm.issubset(raw_set):
                score += 4.0

            # Exact section number mention boost
            if explicit_num and sec.number == explicit_num:
                score += 10.0

            # Bigram phrase match boost (e.g. "outside india", "casual leave")
            for i in range(len(raw_tokens) - 1):
                if (raw_tokens[i], raw_tokens[i + 1]) in self._doc_bigrams[idx]:
                    score += 2.5

            # Canonical section boost for handbook abbreviations (from Appendix B.1)
            for tok in raw_set:
                if self.abbr_sections.get(tok) == sec.number:
                    score += 4.5

            if score > 0:
                scored.append((idx, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        if not scored:
            return []

        best_idx, best_score = scored[0]
        if not self._is_supported(raw_tokens, best_idx, best_score):
            return []

        return [(self.sections[idx], sc) for idx, sc in scored[:top_k]]

    def _is_supported(self, raw_tokens: list[str], best_idx: int, best_score: float) -> bool:
        """Verify the top section genuinely covers the specific topic of the query."""
        if best_score < 1.2:
            return False

        doc_vocab = set(self._doc_tf[best_idx].keys())
        specific_tokens = [
            t for t in raw_tokens if t not in GENERIC_HR_WORDS and not t.isdigit()
        ]
        if not specific_tokens:
            # All query words were generic HR words; require higher score
            return best_score >= 3.0

        matched_specific = 0
        unmatched_specific = 0
        for tok in specific_tokens:
            candidates = [tok] + [
                normalize_token(s) for s in SYNONYMS.get(tok, ())
            ]
            if any(c in doc_vocab for c in candidates):
                matched_specific += 1
            else:
                unmatched_specific += 1

        if matched_specific == 0:
            return False

        # Check if any completely out-of-handbook concrete noun appears in the query
        # (not in any active section at all, even via synonyms).
        missing_from_handbook = 0
        for tok in specific_tokens:
            candidates = [tok] + [
                normalize_token(s) for s in SYNONYMS.get(tok, ())
            ]
            if not any(c in self._df for c in candidates):
                missing_from_handbook += 1

        if missing_from_handbook >= 2:
            return False
        if missing_from_handbook >= 1 and unmatched_specific >= matched_specific:
            return False
        if missing_from_handbook == 1 and len(specific_tokens) <= 4 and best_score < 8.5:
            return False

        # If more specific tokens are missing from the section than matched,
        # the query is likely asking about an uncovered subject.
        if unmatched_specific > matched_specific and best_score < 7.5:
            return False

        return True
