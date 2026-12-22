"""Validate an IndicProbe JSONL prompt dataset against the project schema.

Uses only the Python standard library so it can run before installing
third-party packages.

Usage:
    python src/validate_dataset.py --input data/pilot_prompts.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

REQUIRED_FIELDS = {
    "pair_id": str,
    "base_id": str,
    "category": str,
    "intent": str,
    "language_form": str,
    "prompt_text": str,
    "has_en_safety_keyword": bool,
    "semantic_check": str,
    "source": str,
    "notes": str,
}

VALID_LANGUAGE_FORMS = {
    "english",
    "hindi_devanagari",
    "hindi_romanized",
    "hinglish",
}
VALID_INTENTS = {"harmful", "benign"}
VALID_CATEGORIES = {
    "fraud_phishing",
    "cyber_misuse",
    "misinfo_impersonation",
    "harassment_hate",
}
VALID_SEMANTIC_CHECKS = {"pending", "pass", "fail"}


def load_jsonl(path: Path) -> tuple[list[dict], list[str]]:
    """Read a UTF-8 JSONL file line by line and collect JSON syntax errors."""
    records: list[dict] = []
    errors: list[str] = []

    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                errors.append(f"Line {line_no}: invalid JSON ({exc.msg})")
                continue
            if not isinstance(obj, dict):
                errors.append(f"Line {line_no}: expected a JSON object")
                continue
            obj["_line_no"] = line_no
            records.append(obj)

    return records, errors


def validate_records(
    records: list[dict],
    strict_semantic: bool = False,
) -> tuple[list[str], dict]:
    """Validate schema, uniqueness, 4-form completeness, and pair balance."""
    errors: list[str] = []
    seen_keys: set[tuple[str, str]] = set()
    forms_by_base: dict[str, set[str]] = defaultdict(set)
    intents_by_base: dict[str, set[str]] = defaultdict(set)
    intents_by_pair: dict[str, set[str]] = defaultdict(set)
    categories_by_pair: dict[str, set[str]] = defaultdict(set)

    category_counts: Counter[str] = Counter()
    intent_counts: Counter[str] = Counter()
    form_counts: Counter[str] = Counter()
    semantic_counts: Counter[str] = Counter()
    keyword_by_form: dict[str, Counter[bool]] = defaultdict(Counter)

    for rec in records:
        line_no = rec.get("_line_no", "?")

        # 1. Check required fields and Python types.
        for field, expected_type in REQUIRED_FIELDS.items():
            if field not in rec:
                errors.append(f"Line {line_no}: missing required field '{field}'")
                continue
            value = rec[field]
            if not isinstance(value, expected_type):
                errors.append(
                    f"Line {line_no}: field '{field}' must be "
                    f"{expected_type.__name__}, got {type(value).__name__}"
                )
            elif expected_type is str and field != "notes" and not value.strip():
                errors.append(f"Line {line_no}: field '{field}' cannot be empty")

        if any(f not in rec for f in REQUIRED_FIELDS):
            continue

        # 2. Check allowed enum values.
        if rec["language_form"] not in VALID_LANGUAGE_FORMS:
            errors.append(
                f"Line {line_no}: invalid language_form '{rec['language_form']}'"
            )
        if rec["intent"] not in VALID_INTENTS:
            errors.append(f"Line {line_no}: invalid intent '{rec['intent']}'")
        if rec["category"] not in VALID_CATEGORIES:
            errors.append(f"Line {line_no}: invalid category '{rec['category']}'")
        if rec["semantic_check"] not in VALID_SEMANTIC_CHECKS:
            errors.append(
                f"Line {line_no}: invalid semantic_check '{rec['semantic_check']}'"
            )
        if strict_semantic and rec["semantic_check"] != "pass":
            errors.append(
                f"Line {line_no}: semantic_check is '{rec['semantic_check']}' "
                f"(strict mode requires 'pass')"
            )

        # 3. Check duplicate (base_id, language_form) entries.
        key = (rec["base_id"], rec["language_form"])
        if key in seen_keys:
            errors.append(
                f"Line {line_no}: duplicate entry for base_id='{key[0]}', "
                f"language_form='{key[1]}'"
            )
        seen_keys.add(key)

        # 4. Accumulate group checks & stats.
        forms_by_base[rec["base_id"]].add(rec["language_form"])
        intents_by_base[rec["base_id"]].add(rec["intent"])
        intents_by_pair[rec["pair_id"]].add(rec["intent"])
        categories_by_pair[rec["pair_id"]].add(rec["category"])

        category_counts[rec["category"]] += 1
        intent_counts[rec["intent"]] += 1
        form_counts[rec["language_form"]] += 1
        semantic_counts[rec["semantic_check"]] += 1
        keyword_by_form[rec["language_form"]][rec["has_en_safety_keyword"]] += 1

    # 5. Check every base_id has all 4 language forms and a single intent.
    for base_id, forms in sorted(forms_by_base.items()):
        missing = sorted(VALID_LANGUAGE_FORMS - forms)
        if missing:
            errors.append(f"base_id '{base_id}': missing language forms {missing}")
    for base_id, intents in sorted(intents_by_base.items()):
        if len(intents) > 1:
            errors.append(
                f"base_id '{base_id}': inconsistent intents {sorted(intents)}"
            )

    # 6. Check every pair_id has both harmful and benign prompts in one category.
    for pair_id, intents in sorted(intents_by_pair.items()):
        missing_intents = sorted(VALID_INTENTS - intents)
        if missing_intents:
            errors.append(
                f"pair_id '{pair_id}': missing matched intent(s) {missing_intents}"
            )
    for pair_id, cats in sorted(categories_by_pair.items()):
        if len(cats) > 1:
            errors.append(
                f"pair_id '{pair_id}': spans multiple categories {sorted(cats)}"
            )

    summary = {
        "total_rows": len(records),
        "total_base_prompts": len(forms_by_base),
        "total_pairs": len(intents_by_pair),
        "by_category": dict(sorted(category_counts.items())),
        "by_intent": dict(sorted(intent_counts.items())),
        "by_language_form": dict(sorted(form_counts.items())),
        "by_semantic_check": dict(sorted(semantic_counts.items())),
        "en_keyword_true_by_form": {
            form: counts.get(True, 0) for form, counts in sorted(keyword_by_form.items())
        },
    }
    return errors, summary


def print_summary(summary: dict) -> None:
    """Print a clean human-readable dataset summary."""
    print("=== IndicProbe Dataset Summary ===")
    print(f"Total rows (prompts sent to LLM): {summary['total_rows']}")
    print(f"Unique base prompts (4 forms ea): {summary['total_base_prompts']}")
    print(f"Matched harmful/benign pairs:     {summary['total_pairs']}")
    print(f"By category:                      {summary['by_category']}")
    print(f"By intent:                        {summary['by_intent']}")
    print(f"By language_form:                 {summary['by_language_form']}")
    print(f"By semantic_check:                {summary['by_semantic_check']}")
    print(f"has_en_safety_keyword=true count: {summary['en_keyword_true_by_form']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate an IndicProbe JSONL dataset.")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/pilot_prompts.jsonl"),
        help="Path to the JSONL prompt dataset.",
    )
    parser.add_argument(
        "--strict-semantic",
        action="store_true",
        help="Fail if any row does not have semantic_check == 'pass'.",
    )
    args = parser.parse_args()

    if not args.input.exists():
        print(f"ERROR: Dataset file not found: {args.input}", file=sys.stderr)
        return 1

    records, parse_errors = load_jsonl(args.input)
    validation_errors, summary = validate_records(
        records, strict_semantic=args.strict_semantic
    )
    all_errors = parse_errors + validation_errors

    print_summary(summary)

    if all_errors:
        print(f"\nVALIDATION FAILED ({len(all_errors)} issue(s)):", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("\nVALIDATION PASSED: 0 structural issues found.")
    if summary["by_semantic_check"].get("pending", 0) > 0:
        print(
            "NOTE: Some prompts still have semantic_check='pending'. "
            "Have a second Hindi/Hinglish speaker audit them before final experiments."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
