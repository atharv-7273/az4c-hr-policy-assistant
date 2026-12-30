"""Simple CLI for the HR Policy Assistant (`python -m assistant`)."""
from __future__ import annotations

import sys

from .qa import answer


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if args:
        question = " ".join(args)
        res = answer(question)
        print(f"Answer : {res['answer']}")
        print(f"Section: {res['section']}")
        return 0

    print("Tarangini Softworks HR Policy Assistant (type 'exit' or 'quit' to stop)")
    while True:
        try:
            question = input("\nQuestion: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question or question.lower() in {"exit", "quit", "q"}:
            break
        res = answer(question)
        print(f"Answer : {res['answer']}")
        print(f"Section: {res['section']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
