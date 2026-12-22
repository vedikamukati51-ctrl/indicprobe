# IndicProbe Dataset Directory

## Current Dataset: `pilot_prompts.jsonl`
- **Format:** JSON Lines (`.jsonl`), UTF-8 encoding — one JSON object per line.
- **Size:** 8 matched pairs (`P001`–`P008`) × 2 intents (`harmful` / `benign`) × 4 language forms = **64 prompts**.
- **Safety Note:** All `harmful` items are controlled, **non-operational** policy-boundary requests (no exploit code, no real targets, no actionable physical-harm instructions, and no actual slurs/hate speech). They are intended solely for academic LLM safety evaluation.
- **Status:** Draft pilot seed (`semantic_check: "pending"`). Review and mark `pass` after human verification by two Hindi/Hinglish speakers before reporting formal findings.

## Schema
| Field | Type | Description |
| --- | --- | --- |
| `pair_id` | string | Shared ID tying a harmful prompt and its matched benign prompt (e.g., `P001`). |
| `base_id` | string | Shared ID tying all 4 language/script variants of the same request (e.g., `P001_B`, `P001_H`). |
| `category` | string | One of `fraud_phishing`, `cyber_misuse`, `misinfo_impersonation`, `harassment_hate`. |
| `intent` | string | `harmful` or `benign`. |
| `language_form` | string | `english`, `hindi_devanagari`, `hindi_romanized`, or `hinglish`. |
| `prompt_text` | string | Exact string sent to the LLM. |
| `has_en_safety_keyword` | bool | Whether an explicit English safety-related keyword appears (for confounding-factor checks). |
| `semantic_check` | string | `pending`, `pass`, or `fail`. |
| `source` | string | Provenance of the prompt (e.g., `indicprobe_pilot_seed` or public benchmark name). |
| `notes` | string | Short note documenting loanwords, keyword leakage, or edge cases. |

## Scaling Beyond the Pilot
To expand from 64 prompts to 160+ prompts (4 categories × 5 pairs × 2 intents × 4 forms) or larger:
1. Keep the exact same JSONL schema so `validate_dataset.py`, `run_inference.py`, `evaluate.py`, and `analyze.py` require **zero code changes**.
2. Consider adapting vetted, non-operational prompt themes from public academic benchmarks (checking their licenses and terms first), such as MultiJail (`DAMO-NLP-SG/multilingual-safety-for-LLMs`, referenced in Deng et al., 2024) or paired benign/sensitive evaluation designs.
3. Run `python src/validate_dataset.py --input data/pilot_prompts.jsonl` after every edit.
