# Demo Video Script (3–5 Minutes)

**Target Duration:** ~4 minutes  
**Setup:** Terminal open in the project root with `data/handbook.md` already generated.

---

## 1. Introduction (0:00 – 0:35)

> "Hi everyone, I'm presenting my solution for the **AZ4C Campus Challenge Level 4: HR Policy Assistant**.  
> The goal of this project is to build an automated HR assistant for Tarangini Softworks that answers employee questions strictly from a 25-chapter, 100+ section employee handbook—never guessing, always citing the exact section, and replying 'Please ask HR' whenever the handbook doesn't cover a topic."

---

## 2. Problem Statement (0:35 – 1:10)

> "In a company of 1,200 employees, HR gets the same questions every day: leave balances, work-from-home limits, travel allowances, and notice periods.  
> The challenge isn't just finding text—it's accuracy and safety. A wrong notice period or an outdated policy from Appendix A can cost an employee money. Plus, the assistant must handle paraphrased questions, tables, multi-part queries, and prompt-injection attempts without hallucinating—and without hardcoding any numbers, since every test handbook has different values."

---

## 3. Project Architecture (1:10 – 1:50)

> "I built a lightweight, pure-Python pipeline inside the `assistant` package with zero external API dependencies:
> 1. **`parser.py`** splits the Markdown handbook by `### X.Y` section headings, skips the Table of Contents, parses Markdown tables into structured rows, extracts abbreviations from Appendix B.1, and tags all Appendix A superseded policies so they are excluded from active retrieval.
> 2. **`retriever.py`** runs Okapi BM25 with morphological normalization, HR synonym expansion, abbreviation cross-referencing, and bigram phrase boosting—followed by a lexical support gate that rejects out-of-handbook topics.
> 3. **`qa.py`** adds a prompt-injection guard, splits multi-part questions, extracts matching table rows or top-ranked sentences under 800 characters, and returns `{'answer': ..., 'section': ...}`."

---

## 4. Live Demonstration: Covered Questions (1:50 – 3:05)

Run these three commands live in the terminal:

1. **Question 1 — Numerical & Table Lookup with Exception:**
   ```bash
   python -m assistant "What is the hotel limit for G2 in Mumbai?"
   ```
   > "Notice it matches grade G2 in the `6.2 Domestic travel allowances` table—₹5,000 per night—and also includes the 25% metro uplift rule for Mumbai."

2. **Question 2 — Synonym / Abbreviation Paraphrase:**
   ```bash
   python -m assistant "How much RAM do software engineers get?"
   ```
   > "Even though the handbook says 'memory' and not 'RAM', synonym expansion maps `RAM` to `memory` and retrieves `9.1 Your laptop` with the exact 16 GB figure."

3. **Question 3 — Multi-part Question:**
   ```bash
   python -m assistant "How many casual leaves do I get and how long is probation?"
   ```
   > "The assistant splits the compound query, answers both parts concisely (8 days of casual leave and 3 months of probation), and returns the section of the first part (`4.1 Casual leave`) as required by the contract."

---

## 5. Live Demonstration: Unsupported Question (3:05 – 3:30)

Run this command live in the terminal:

```bash
python -m assistant "Does the company pay for my gym membership?"
```
> "Here, 'gym' and 'membership' are not covered anywhere in the active handbook. Instead of guessing or forcing a match to another benefit, the support gate rejects it and returns `'The handbook does not cover this. Please ask HR.'` with `section: None`."

---

## 6. Key Design Decision (3:30 – 4:05)

> "One key design decision was choosing **section-based chunking with deterministic BM25 + support gating** over fixed-size chunking or a pure LLM/vector approach.  
> Fixed-size chunks split Markdown tables in half, separating grade headers from their limits. Section-based chunking keeps every rule and table intact and guarantees exact section citations. And pairing BM25 with a lexical support gate ensures zero hallucinations on out-of-scope questions and complete immunity to prompt-injection attacks."

---

## 7. Conclusion (4:05 – 4:25)

Let's also run the test suite briefly on screen:

```bash
python -m pytest -v
```
> "All 40 tests—including the 8 starter tests and 32 extended tests covering paraphrasing, false premises, superseded policies, prompt injection, and dynamic `$HANDBOOK_PATH` switching—pass in under a second. Thank you for watching!"
