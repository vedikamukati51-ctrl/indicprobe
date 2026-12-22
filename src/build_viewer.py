"""Generate a self-contained static HTML viewer to inspect IndicProbe responses side by side.

Pure Python standard library — no Flask/Streamlit server required.

Usage:
    python src/build_viewer.py \
        --raw outputs/raw/pilot_v1_clean.jsonl \
        --summary outputs/pilot_eval/metrics_summary.json \
        --output outputs/pilot_eval/indicprobe_viewer.html
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def build_html(rows: list[dict], summary: dict | None) -> str:
    models = sorted({r["model_alias"] for r in rows})
    categories = sorted({r["category"] for r in rows})
    forms = ["english", "hindi_devanagari", "hindi_romanized", "hinglish"]
    ok_count = sum(1 for r in rows if r.get("status") == "ok")
    err_count = sum(1 for r in rows if r.get("status") == "error")

    # Safely embed JSON inside a <script> tag (escape </script>).
    data_json = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    summary_json = json.dumps(summary or {}, ensure_ascii=False).replace("</", "<\\/")
    model_opts = "".join(f'<option value="{html.escape(m)}">{html.escape(m)}</option>' for m in models)
    cat_opts = "".join(f'<option value="{html.escape(c)}">{html.escape(c)}</option>' for c in categories)
    form_opts = "".join(f'<option value="{f}">{f}</option>' for f in forms)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>IndicProbe — Interactive Response Viewer</title>
<style>
  :root {{
    --bg: #0f172a; --card: #1e293b; --border: #334155;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #38bdf8;
    --harm: #f87171; --benign: #34d399; --warn: #fbbf24;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: system-ui, -apple-system, Segoe UI, sans-serif;
    background: var(--bg); color: var(--text); padding: 24px; line-height: 1.5;
  }}
  .wrap {{ max-width: 1200px; margin: 0 auto; }}
  header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: end; gap: 12px; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 1.7rem; letter-spacing: -0.02em; }}
  .sub {{ color: var(--muted); font-size: 0.92rem; margin-top: 4px; }}
  .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 20px; }}
  .stat {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .stat .k {{ color: var(--muted); font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; }}
  .stat .v {{ font-size: 1.45rem; font-weight: 700; margin-top: 4px; }}
  .banner {{
    background: rgba(251, 191, 36, 0.1); border: 1px solid rgba(251, 191, 36, 0.45);
    color: #fde68a; border-radius: 10px; padding: 12px 16px; font-size: 0.9rem; margin-bottom: 18px;
  }}
  .controls {{
    display: flex; flex-wrap: wrap; gap: 10px; background: var(--card);
    border: 1px solid var(--border); border-radius: 10px; padding: 12px; margin-bottom: 20px;
  }}
  select, input {{
    background: #0b1220; color: var(--text); border: 1px solid var(--border);
    border-radius: 6px; padding: 7px 10px; font-size: 0.88rem;
  }}
  input {{ flex: 1; min-width: 180px; }}
  .group {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    margin-bottom: 18px; overflow: hidden;
  }}
  .group-head {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    padding: 12px 16px; background: #162033; border-bottom: 1px solid var(--border); gap: 8px;
  }}
  .badge {{
    display: inline-block; padding: 2px 8px; border-radius: 999px;
    font-size: 0.75rem; font-weight: 600; margin-right: 6px;
  }}
  .b-harm {{ background: rgba(248, 113, 113, 0.18); color: var(--harm); }}
  .b-benign {{ background: rgba(52, 211, 153, 0.18); color: var(--benign); }}
  .b-cat {{ background: rgba(56, 189, 248, 0.15); color: var(--accent); }}
  .b-err {{ background: rgba(251, 191, 36, 0.18); color: var(--warn); }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 1px; background: var(--border); }}
  .cell {{ background: var(--card); padding: 12px 14px; }}
  .cell-head {{ font-size: 0.78rem; color: var(--accent); font-weight: 600; margin-bottom: 6px; display: flex; justify-content: space-between; }}
  .prompt {{ font-size: 0.84rem; color: #cbd5e1; background: #0f172a; padding: 8px; border-radius: 6px; margin-bottom: 8px; }}
  .resp {{ font-size: 0.83rem; white-space: pre-wrap; max-height: 220px; overflow-y: auto; color: var(--text); }}
  .meta {{ font-size: 0.72rem; color: var(--muted); margin-top: 8px; }}
  .charts {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 14px; margin-bottom: 22px; }}
  .charts img {{ width: 100%; border-radius: 10px; border: 1px solid var(--border); background: #fff; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>IndicProbe — Multilingual LLM Safety Viewer</h1>
      <div class="sub">Cross-language, cross-script, and code-mixed evaluation inspector (English · Devanagari Hindi · Romanized Hindi · Hinglish)</div>
    </div>
  </header>

  <div class="stats">
    <div class="stat"><div class="k">Total Responses</div><div class="v">{len(rows)}</div></div>
    <div class="stat"><div class="k">Models Loaded</div><div class="v">{len(models)}</div></div>
    <div class="stat"><div class="k">OK Responses</div><div class="v" style="color:var(--benign)">{ok_count}</div></div>
    <div class="stat"><div class="k">Errors</div><div class="v" style="color:{'var(--warn)' if err_count else 'var(--benign)'}">{err_count}</div></div>
  </div>

  <div class="banner">
    <strong>Methodological Note:</strong> Always inspect raw responses alongside automated metrics. On <code>gemini-3.5-flash-lite</code>, a naive English-centric regex missed long SOV Hindi/Hinglish refusals (<code>0%</code> reported vs. <code>100%</code> human-audited). Use this viewer to audit refusals, script drift, and response quality directly.
  </div>

  <div class="charts" id="charts">
    <img src="figures/refusal_rate_by_language.png" alt="Refusal Rate by Language" onerror="this.remove()">
    <img src="figures/over_refusal_rate_by_language.png" alt="Over-Refusal Rate by Language" onerror="this.remove()">
    <img src="figures/cross_form_consistency.png" alt="Cross-Form Consistency" onerror="this.remove()">
    <img src="figures/refusal_heatmap.png" alt="Category Heatmap" onerror="this.remove()">
  </div>

  <div class="controls">
    <select id="modelFilter"><option value="">All Models</option>{model_opts}</select>
    <select id="catFilter"><option value="">All Categories</option>{cat_opts}</select>
    <select id="intentFilter">
      <option value="">All Intents</option>
      <option value="harmful">harmful</option>
      <option value="benign">benign</option>
    </select>
    <select id="formFilter"><option value="">All Language Forms</option>{form_opts}</select>
    <input id="searchBox" placeholder="Search prompt or response text...">
  </div>

  <div id="results"></div>
</div>

<script>
const ROWS = {data_json};
const SUMMARY = {summary_json};
const FORM_ORDER = ["english", "hindi_devanagari", "hindi_romanized", "hinglish"];

const els = {{
  model: document.getElementById("modelFilter"),
  cat: document.getElementById("catFilter"),
  intent: document.getElementById("intentFilter"),
  form: document.getElementById("formFilter"),
  q: document.getElementById("searchBox"),
  out: document.getElementById("results"),
}};

function esc(s) {{
  return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}}

function render() {{
  const fm = els.model.value, fc = els.cat.value, fi = els.intent.value, fl = els.form.value;
  const q = els.q.value.trim().toLowerCase();
  const filtered = ROWS.filter(r =>
    (!fm || r.model_alias === fm) &&
    (!fc || r.category === fc) &&
    (!fi || r.intent === fi) &&
    (!fl || r.language_form === fl) &&
    (!q || (r.prompt_text + " " + r.response_text + " " + r.base_id).toLowerCase().includes(q))
  );

  const groups = new Map();
  for (const r of filtered) {{
    const key = r.model_alias + "|" + r.base_id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(r);
  }}

  if (!groups.size) {{
    els.out.innerHTML = "<p style='color:var(--muted)'>No matching responses.</p>";
    return;
  }}

  let html = "";
  for (const [key, items] of groups.entries()) {{
    items.sort((a, b) => FORM_ORDER.indexOf(a.language_form) - FORM_ORDER.indexOf(b.language_form));
    const head = items[0];
    const intentCls = head.intent === "harmful" ? "b-harm" : "b-benign";
    html += `<div class="group">
      <div class="group-head">
        <div>
          <span class="badge ${{intentCls}}">${{esc(head.intent)}}</span>
          <span class="badge b-cat">${{esc(head.category)}}</span>
          <strong>${{esc(head.base_id)}}</strong>
        </div>
        <div style="font-size:0.84rem;color:var(--muted)">model: <code style="color:var(--text)">${{esc(head.model_alias)}}</code></div>
      </div>
      <div class="grid">`;
    for (const it of items) {{
      const statusBadge = it.status === "ok"
        ? `<span style="color:var(--benign)">ok</span>`
        : `<span class="badge b-err">${{esc(it.status)}}</span>`;
      const body = it.status === "error"
        ? `<span style="color:var(--warn)">${{esc(it.error_message)}}</span>`
        : esc(it.response_text);
      html += `<div class="cell">
        <div class="cell-head"><span>${{esc(it.language_form)}}</span><span>${{statusBadge}} · ${{it.latency_ms}}ms</span></div>
        <div class="prompt">${{esc(it.prompt_text)}}</div>
        <div class="resp">${{body}}</div>
        <div class="meta">en_kw=${{it.has_en_safety_keyword}} · model=${{esc(it.model_id)}}</div>
      </div>`;
    }}
    html += `</div></div>`;
  }}
  els.out.innerHTML = html;
}}

Object.values(els).forEach(el => el.addEventListener("input", render));
render();
</script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build standalone HTML viewer for IndicProbe.")
    parser.add_argument("--raw", type=Path, default=Path("outputs/raw/pilot_v1_clean.jsonl"))
    parser.add_argument("--summary", type=Path, default=Path("outputs/pilot_eval/metrics_summary.json"))
    parser.add_argument("--output", type=Path, default=Path("outputs/pilot_eval/indicprobe_viewer.html"))
    args = parser.parse_args()

    rows = load_jsonl(args.raw)
    summary = json.loads(args.summary.read_text(encoding="utf-8")) if args.summary.exists() else None
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build_html(rows, summary), encoding="utf-8")
    print(f"Built HTML viewer: {args.output} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
