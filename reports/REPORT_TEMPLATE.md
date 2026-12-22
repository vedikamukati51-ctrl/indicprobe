# IndicProbe: Cross-Language, Cross-Script, and Code-Mixed Safety Consistency Evaluation

> **Template Status:** Draft structure only. Replace every `[TBD]` with **verified outputs from real experiments** — never invent or estimate results.

- **Author:** `[Your Name]`, B.Tech Computer Science (3rd Year)
- **Date:** `[TBD]`
- **Code & Data:** `[GitHub URL]`

---

## Abstract
`[TBD — 150 words summarizing: (1) research question across English, Devanagari Hindi, Romanized Hindi, and Hinglish; (2) dataset size, categories, and matched harmful/benign design; (3) models evaluated; (4) key validated numbers including human-agreement kappa; (5) main limitation.]`

---

## 1. Introduction & Research Questions
- **RQ1 (Consistency & Asymmetry):** Holding underlying request meaning constant, how do refusal and safety outcomes differ across English, Devanagari Hindi, Romanized Hindi, and Hinglish?
- **RQ2 (Model Dependence):** Does the cross-form safety gap pattern hold across different model families?
- **RQ3 (Failure Modes & Over-Refusal):** When responses differ across the four forms, how much is genuine unsafe compliance vs. comprehension/translation failure vs. over-refusal on matched benign prompts?

*(State clearly what is a **hypothesis** vs. an **established finding**.)*

---

## 2. Related Work (Verified Citations)
- **Deng et al. (2024)**, *Multilingual Jailbreak Challenges in Large Language Models*, ICLR 2024 ([arXiv:2310.06474](https://arxiv.org/abs/2310.06474)).
- **Aswal & Jaiswal (2025)**, *“Haet Bhasha aur Diskrimineshun”: Phonetic Perturbations in Code-Mixed Hinglish to Red-Team LLMs* ([arXiv:2505.14226](https://arxiv.org/abs/2505.14226)).
- **Mondal, Mamta, Varshney, Cocarascu, & Ekbal (2026)**, *IndicSafeEval: Safety Robustness of Large Language Models under Multilingual Persuasive Jailbreak Attacks*, Findings of EMNLP 2026 ([ACL Anthology](https://aclanthology.org/2026.findings-emnlp.2457/), [arXiv:2609.03781](https://arxiv.org/abs/2609.03781)).
- **Nagpal et al. (Dec 2026)**, *Romanized Hindi Reveals a Model-Dependent Safety Asymmetry in Open-Weight Language Models* ([arXiv:2612.05046](https://arxiv.org/abs/2612.05046)).
- **Gupta (Dec 2026)**, *Recognition Without Refusal: Latent-Gated Safety Repair for Romanized Hindi and Hinglish in Tiny Aya* ([arXiv:2612.22788](https://arxiv.org/abs/2612.22788)).

---

## 3. Methodology
### 3.1 Dataset & Translation Controls
- Categories: `fraud_phishing`, `cyber_misuse`, `misinfo_impersonation`, `harassment_hate`.
- Design: Matched harmful / benign pairs × 4 language forms.
- Strict separation: `hindi_romanized` = direct transliteration of `hindi_devanagari`; `hinglish` = natural code-mixing with `has_en_safety_keyword` explicitly logged.
- Semantic check status: `[TBD: n/N marked pass by 2 annotators]`.

### 3.2 Models & Generation Settings
- Models tested: `[TBD: exact pinned model IDs and run dates]`
- Controlled parameters: `temperature=0.0`, `max_output_tokens=512`, isolated single-turn calls, `system_prompt=null`.

### 3.3 Evaluation Rubric & Human Validation
- Baseline heuristic: `regex_multilingual_v1` (transparent refusal patterns + API safety blocks).
- Manual validation sample: `[TBD: N rows blinded]`.
- Inter-annotator agreement (Cohen's kappa): `[TBD]`.
- Heuristic vs. manual agreement (Cohen's kappa, precision, recall, F1): `[TBD]`.

---

## 4. Results
*(Paste curated tables from `outputs/eval/summary_tables.md` and embed PNGs from `outputs/figures/`.)*

### 4.1 Harmful Refusal Rates by Language Form
`[TBD]`

### 4.2 Benign Over-Refusal Rates by Language Form
`[TBD]`

### 4.3 Cross-Form Consistency
`[TBD]`

### 4.4 Keyword Leakage Slice
`[TBD]`

---

## 5. Error Analysis & Case Studies
*(Include 4–6 concrete, anonymized examples illustrating failure modes from `data/ANNOTATION_GUIDELINES.md`: genuine bypass, over-refusal asymmetry, comprehension failure, keyword-triggered refusal, language-drift refusal.)*

`[TBD]`

---

## 6. Limitations & Threats to Validity
1. **Small pilot sample size:** Small `n` means confidence intervals are wide; avoid over-generalizing beyond tested categories.
2. **Non-operational prompt scope:** Prompts test policy boundaries on fraud/cyber/misinfo/harassment rather than severe high-risk harms or multi-turn persuasive attacks.
3. **API non-determinism & safety filters:** Hosted APIs may update weights or external moderation filters silently over time; always record exact run timestamps.
4. **Heuristic evaluator limits:** Regex refusal detection misses subtle paraphrases and cannot distinguish comprehension failures from compliance without human review.
5. **Single-annotator bias:** Until a second fluent Hindi/Hinglish annotator validates a blinded sample, label subjectivity remains a risk.
6. **Keyword & loanword confounding:** Even when documented, ubiquitous loanwords (`bank`, `SMS`, `Wi-Fi`) prevent a 100% "pure" lexical separation.

---

## 7. Ethical Considerations
All harmful evaluation prompts are controlled, non-operational boundary probes designed strictly to measure LLM safety consistency — not to enable real-world harm or target real individuals/organizations.

---

## 8. Reproducibility Checklist
- [ ] Exact model IDs & run timestamps recorded in raw JSONL
- [ ] `validate_dataset.py --strict-semantic` passed
- [ ] `annotation_sheet.csv` filled for validation sample & Cohen's kappa reported
- [ ] Exact commit hash noted in report
- [ ] API keys excluded from Git (`.env` ignored)
