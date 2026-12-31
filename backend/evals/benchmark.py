"""Run the live eval once per candidate model, in parallel, and print a comparison table.

Goes through OpenRouter, so one key covers every provider:

    cd backend
    OPENAI_API_KEY=<openrouter key> python -m evals.benchmark
    OPENAI_API_KEY=... python -m evals.benchmark --models openai/gpt-6-luna,deepseek/deepseek-v4.1-flash --max-cost 0.2

Each candidate runs every feature (chat, draft, digest) in its own process with its own throwaway
database. --max-cost is per model, so the most a full benchmark can spend is about models x max-cost.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
OPENROUTER = "https://openrouter.ai/api/v1"

# gpt-4.1 is today's chat model and serves as the baseline. OpenRouter lists gpt-4.1-mini as
# expiring on 2027-01-14, so it is here for reference only.
CANDIDATES = [
    "openai/gpt-4.1",
    "openai/gpt-4.1-mini",
    "openai/gpt-4.1-nano",
    "openai/gpt-4o-mini",
    "openai/gpt-6-luna",
    "google/gemini-2.5-flash",
    "google/gemini-3.1-flash-lite",
    "deepseek/deepseek-v4.1-flash",
]


def run_model(model: str, out_dir: Path, max_cost: float, repeat: int) -> dict[str, Any]:
    out = out_dir / (model.replace("/", "_") + ".json")
    env = {**os.environ, "OPENAI_BASE_URL": os.environ.get("OPENAI_BASE_URL") or OPENROUTER}
    cmd = [sys.executable, "-m", "evals.ai_eval", "--chat-model", model, "--draft-model", model,
           "--digest-model", model, "--max-cost", str(max_cost), "--repeat", str(repeat), "--json", str(out)]
    proc = subprocess.run(cmd, cwd=BACKEND_ROOT, env=env, capture_output=True, text=True)
    out.with_suffix(".log").write_text(proc.stdout + proc.stderr)
    if not out.exists():
        lines = (proc.stderr or proc.stdout).strip().splitlines()
        return {"model": model, "error": lines[-1] if lines else f"exit code {proc.returncode}"}
    return {"model": model, **json.loads(out.read_text())}


def table(rows: list[dict[str, Any]]) -> str:
    lines = ["| Model | Pass | Chat | Draft | Digest | p95 | USD per request |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        if "error" in r:
            lines.append(f"| {r['model']} | error: {r['error']} | | | | | |")
            continue
        s, k = r["summary"], r["summary"]["by_kind"]
        cost = "?" if s["cost_usd_per_request"] is None else f"{s['cost_usd_per_request']:.5f}"
        early = " (stopped early)" if s["stopped_early"] else ""
        lines.append(f"| {r['model']} | {s['pass_rate']:.0%}{early} | {k.get('chat', '-')} | {k.get('draft', '-')} "
                     f"| {k.get('digest', '-')} | {s['latency_p95_s']:.1f}s | {cost} |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default=",".join(CANDIDATES), help="comma-separated OpenRouter model ids")
    ap.add_argument("--max-cost", type=float, default=0.5, help="USD per model")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", help="directory for per-model JSON and logs")
    args = ap.parse_args()
    if not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is not set.", file=sys.stderr)
        return 2
    out_dir = Path(args.out or tempfile.mkdtemp(prefix="gym-benchmark-")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda m: run_model(m, out_dir, args.max_cost, args.repeat), models))
    print(table(rows))
    print(f"\nDetails: {out_dir}")
    return 1 if any("error" in r for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
