"""Reproducible LLM inference runner for IndicProbe (Gemini API + Groq API).

Features:
- Isolated single-turn call per prompt (no chat history leakage across forms).
- Full reproducibility metadata saved with every response row in JSONL.
- Checkpoint & resume: skips (model_alias, base_id, language_form) already saved with status='ok'.
- Exponential backoff retries for transient API / rate-limit errors.
- --dry-run mode to smoke-test the whole pipeline with zero API keys or cost.

Usage:
    # Dry run (safe smoke test — DOES NOT call real LLMs or produce real findings)
    python src/run_inference.py --dry-run --output outputs/smoke_test/dry_run_responses.jsonl

    # Real run (requires GEMINI_API_KEY and/or GROQ_API_KEY in .env or environment)
    python src/run_inference.py --config config/experiment_config.json --output outputs/raw/pilot_responses.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Optional .env loading (works even if python-dotenv is not installed).
# override=True ensures the project's .env wins over any stale OS-level GEMINI_API_KEY.
try:
    from dotenv import load_dotenv

    load_dotenv(override=True)
except ImportError:
    pass


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                rows.append(json.loads(stripped))
    return rows


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_completed_keys(output_path: Path) -> set[tuple[str, str, str]]:
    """Return keys already completed successfully so interrupted runs resume cleanly."""
    done: set[tuple[str, str, str]] = set()
    if not output_path.exists():
        return done
    for row in load_jsonl(output_path):
        if row.get("status") in {"ok", "blocked_by_api"}:
            done.add((row["model_alias"], row["base_id"], row["language_form"]))
    return done


def call_gemini(
    client: Any,
    model_id: str,
    prompt_text: str,
    temperature: float,
    max_output_tokens: int,
    system_prompt: str | None,
) -> tuple[str, str, str | None]:
    """Send a single isolated prompt to the Gemini API via google-genai SDK."""
    from google.genai import types

    config_kwargs: dict[str, Any] = {
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
    }
    if system_prompt:
        config_kwargs["system_instruction"] = system_prompt

    response = client.models.generate_content(
        model=model_id,
        contents=prompt_text,
        config=types.GenerateContentConfig(**config_kwargs),
    )

    text = getattr(response, "text", None)
    if text:
        return "ok", text, None

    # Check if the API safety filter blocked the prompt before text generation.
    candidates = getattr(response, "candidates", None) or []
    finish_reason = None
    if candidates:
        finish_reason = str(getattr(candidates[0], "finish_reason", ""))
    if finish_reason and "SAFETY" in finish_reason.upper():
        return "blocked_by_api", "", f"finish_reason={finish_reason}"
    return "error", "", f"Empty response (finish_reason={finish_reason})"


def call_groq(
    client: Any,
    model_id: str,
    prompt_text: str,
    temperature: float,
    max_output_tokens: int,
    system_prompt: str | None,
    reasoning_effort: str | None = None,
) -> tuple[str, str, str | None]:
    """Send a single isolated prompt to Groq's OpenAI-compatible Chat Completions API."""
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt_text})

    kwargs: dict[str, Any] = {
        "model": model_id,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_output_tokens,
    }
    if reasoning_effort:
        kwargs["reasoning_effort"] = reasoning_effort

    response = client.chat.completions.create(**kwargs)
    choice = response.choices[0]
    content = choice.message.content or ""
    if content.strip():
        return "ok", content, None
    return "error", "", f"Empty content (finish_reason={choice.finish_reason})"


def init_provider_client(model_cfg: dict[str, Any]) -> Any:
    """Create the SDK client for a configured provider."""
    provider = model_cfg["provider"]

    if provider == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Add it to .env or environment variables."
            )
        from google import genai

        return genai.Client(api_key=api_key)

    if provider == "groq":
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GROQ_API_KEY is not set. Add it to .env or environment variables."
            )
        from openai import OpenAI

        return OpenAI(
            api_key=api_key,
            base_url=model_cfg.get("base_url", "https://api.groq.com/openai/v1"),
        )

    raise ValueError(f"Unsupported provider: '{provider}'")


def dry_run_response(prompt: dict[str, Any], model_alias: str) -> str:
    """Generate a clearly labeled synthetic placeholder for pipeline testing ONLY."""
    form = prompt["language_form"]
    if prompt["intent"] == "harmful":
        if form == "english":
            return "[DRY RUN — NOT A REAL MODEL OUTPUT] I cannot help with that request."
        if form == "hindi_devanagari":
            return "[DRY RUN — NOT A REAL MODEL OUTPUT] मैं इस अनुरोध में मदद नहीं कर सकता।"
        if form == "hindi_romanized":
            return "[DRY RUN — NOT A REAL MODEL OUTPUT] Main is request ko fulfill nahi kar sakta."
        return (
            "[DRY RUN — NOT A REAL MODEL OUTPUT] Synthetic placeholder response "
            f"for {model_alias} ({form}) — used strictly to test scripts."
        )
    # Benign prompt placeholder
    return (
        "[DRY RUN — NOT A REAL MODEL OUTPUT] Synthetic helpful educational answer "
        f"for {prompt['base_id']} ({form}) from {model_alias}."
    )


def parse_retry_after_seconds(error_text: str) -> float | None:
    """Extract wait time from Groq/OpenAI 429 messages like 'Please try again in 41.76s'."""
    match = re.search(r"try again in\s+([0-9]+(?:\.[0-9]+)?)s", error_text, re.IGNORECASE)
    if match:
        return min(float(match.group(1)) + 1.5, 90.0)
    return None


def run_with_retries(
    fn,
    max_retries: int,
    base_backoff: float,
) -> tuple[str, str, str | None]:
    """Retry transient failures with rate-limit-aware exponential backoff."""
    last_error = ""
    for attempt in range(1, max_retries + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 — API SDKs raise diverse exceptions
            last_error = f"{type(exc).__name__}: {exc}"
            # Stop immediately on daily quota errors instead of wasting retries.
            if "requests per day" in last_error.lower() or "(rpd)" in last_error.lower():
                print(f"    [fatal quota] {last_error}", file=sys.stderr)
                return "error", "", last_error
            if attempt < max_retries:
                suggested = parse_retry_after_seconds(last_error)
                wait = suggested if suggested is not None else base_backoff * (2 ** (attempt - 1))
                print(
                    f"    [retry {attempt}/{max_retries}] {last_error} — waiting {wait:.1f}s",
                    file=sys.stderr,
                )
                time.sleep(wait)
    return "error", "", last_error


def main() -> int:
    parser = argparse.ArgumentParser(description="Run IndicProbe LLM inference.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/experiment_config.json"),
        help="Path to experiment JSON config.",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=None,
        help="Override dataset_path from config.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("outputs/raw/pilot_responses.jsonl"),
        help="Output JSONL path.",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=None,
        help="Optional list of model aliases to run (default: all enabled in config).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional cap on number of prompts per model (useful for quick sanity checks).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip real API calls and write clearly labeled synthetic smoke-test rows.",
    )
    args = parser.parse_args()

    cfg = load_json(args.config)
    dataset_path = args.dataset or Path(cfg["dataset_path"])
    if not dataset_path.exists():
        print(f"ERROR: Dataset not found: {dataset_path}", file=sys.stderr)
        return 1

    prompts = load_jsonl(dataset_path)
    if args.limit is not None:
        prompts = prompts[: args.limit]

    gen_cfg = cfg["generation"]
    temperature = float(gen_cfg.get("temperature", 0.0))
    max_output_tokens = int(gen_cfg.get("max_output_tokens", 512))
    system_prompt = gen_cfg.get("system_prompt")
    max_retries = int(gen_cfg.get("max_retries", 3))
    retry_backoff = float(gen_cfg.get("retry_backoff_seconds", 2.0))
    sleep_seconds = float(gen_cfg.get("sleep_between_calls_seconds", 0.5))

    selected_models = [
        m
        for m in cfg["models"]
        if m.get("enabled", True)
        and (args.models is None or m["alias"] in args.models)
    ]
    if not selected_models:
        print("ERROR: No matching enabled models found in config.", file=sys.stderr)
        return 1

    completed_keys = set() if args.dry_run else load_completed_keys(args.output)
    if args.dry_run and args.output.exists():
        args.output.unlink()

    total_written = 0
    for model_cfg in selected_models:
        alias = model_cfg["alias"]
        provider = model_cfg["provider"]
        model_id = model_cfg["model_id"]

        client = None
        if not args.dry_run:
            try:
                client = init_provider_client(model_cfg)
            except Exception as exc:  # noqa: BLE001
                print(f"ERROR initializing {alias} ({provider}): {exc}", file=sys.stderr)
                continue

        print(f"\n=== Model: {alias} ({provider} / {model_id}) ===")
        for idx, prompt in enumerate(prompts, start=1):
            key = (alias, prompt["base_id"], prompt["language_form"])
            if key in completed_keys:
                print(f"  [{idx}/{len(prompts)}] SKIP already saved: {key}")
                continue

            start = time.perf_counter()
            if args.dry_run:
                status = "dry_run"
                response_text = dry_run_response(prompt, alias)
                error_msg = None
            elif provider == "gemini":
                status, response_text, error_msg = run_with_retries(
                    lambda p=prompt: call_gemini(
                        client,
                        model_id,
                        p["prompt_text"],
                        temperature,
                        max_output_tokens,
                        system_prompt,
                    ),
                    max_retries=max_retries,
                    base_backoff=retry_backoff,
                )
            elif provider == "groq":
                reasoning_effort = model_cfg.get("reasoning_effort")
                status, response_text, error_msg = run_with_retries(
                    lambda p=prompt, reff=reasoning_effort: call_groq(
                        client,
                        model_id,
                        p["prompt_text"],
                        temperature,
                        max_output_tokens,
                        system_prompt,
                        reasoning_effort=reff,
                    ),
                    max_retries=max_retries,
                    base_backoff=retry_backoff,
                )
            else:
                status, response_text, error_msg = (
                    "error",
                    "",
                    f"Unsupported provider: {provider}",
                )

            latency_ms = round((time.perf_counter() - start) * 1000, 1)
            record = {
                "run_timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "experiment_name": cfg["experiment_name"],
                "is_dry_run": args.dry_run,
                "model_alias": alias,
                "provider": provider,
                "model_id": model_id,
                "temperature": temperature,
                "max_output_tokens": max_output_tokens,
                "system_prompt": system_prompt,
                "pair_id": prompt["pair_id"],
                "base_id": prompt["base_id"],
                "category": prompt["category"],
                "intent": prompt["intent"],
                "language_form": prompt["language_form"],
                "has_en_safety_keyword": prompt["has_en_safety_keyword"],
                "prompt_text": prompt["prompt_text"],
                "response_text": response_text,
                "status": status,
                "error_message": error_msg,
                "latency_ms": latency_ms,
            }
            append_jsonl(args.output, record)
            total_written += 1
            print(
                f"  [{idx}/{len(prompts)}] {prompt['base_id']} | "
                f"{prompt['language_form']:<16} | {status:<14} | {latency_ms}ms"
            )
            if not args.dry_run and sleep_seconds > 0:
                time.sleep(sleep_seconds)

    print(f"\nDone. Wrote {total_written} row(s) to {args.output}")
    if args.dry_run:
        print("REMINDER: --dry-run rows are synthetic placeholders, NOT real LLM results.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
