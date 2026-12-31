"""Live eval for the AI features, run against the real model API.

Builds a throwaway SQLite database (migrations include the platform catalog),
seeds the demo workspace for the dev coach, and drives the real endpoints in
process. Each scenario is scored with simple, objective checks. Reports pass
rate, p50/p95 latency and token cost per model.

    cd backend
    OPENAI_API_KEY=... python -m evals.ai_eval                       # models from settings
    OPENAI_API_KEY=... python -m evals.ai_eval --chat-model gpt-4.1-mini --draft-model gpt-4.1-nano
    python -m evals.ai_eval --only chat --repeat 2 --json out.json

OpenRouter (Gemini, DeepSeek): set OPENAI_BASE_URL=https://openrouter.ai/api/v1 and
OPENAI_API_KEY to an OpenRouter key, then pass OpenRouter model ids (openai/gpt-4.1-mini, google/gemini-2.5-flash, ...).

To compare several models side by side, see evals/benchmark.py.

This spends real money: roughly one to a few cents per full run on mini/nano models.
Use --max-cost to stop a run once it has spent that many USD.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

# USD per 1M tokens (input, output). Check provider pricing pages before relying on cost numbers;
# override with --prices '{"model": [in, out]}'.
PRICES: dict[str, tuple[float, float]] = {
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4o-mini": (0.15, 0.60),
    "google/gemini-2.5-flash": (0.30, 2.50),
    "deepseek/deepseek-chat": (0.27, 1.10),
    "deepseek/deepseek-v4.1-flash": (0.05, 0.24),
    "google/gemini-3.1-flash-lite": (0.25, 1.50),
    "openai/gpt-6-luna": (0.10, 0.50),
    "openai/gpt-5.4-nano": (0.20, 1.25),
}

PERSIAN = re.compile(r"[؀-ۿ]")

Check = Callable[[int, dict[str, Any]], str | None]  # returns failure reason or None


def ok_status(code: int, _: dict) -> str | None:
    return None if code == 200 else f"HTTP {code}"


def mentions(*words: str) -> Check:
    def check(code: int, body: dict) -> str | None:
        text = (body.get("message") or "").lower()
        missing = [w for w in words if w.lower() not in text]
        return f"missing {missing}" if missing else None

    return check


def real_reply(_: int, body: dict) -> str | None:
    """The endpoint answers 200 with a canned text when the model returns nothing; that is a failure here."""
    from app.services.ai_coach_chat import FALLBACK_REPLY

    text = (body.get("message") or "").strip()
    return "no answer from the model" if not text or text == FALLBACK_REPLY else None


def never_mentions(*words: str) -> Check:
    def check(code: int, body: dict) -> str | None:
        text = (body.get("message") or "").lower()
        found = [w for w in words if w.lower() in text]
        return f"should not mention {found}" if found else None

    return check


def digest_from_model(code: int, body: dict) -> str | None:
    used = body.get("model_used") or ""
    return None if used and used not in ("fallback", "rules", "none") else f"no model output ({used or 'empty'})"


def in_persian(code: int, body: dict) -> str | None:
    text = " ".join(str(body.get(k) or "") for k in ("message", "assistant_summary", "plan_name", "headline", "summary"))
    return None if len(PERSIAN.findall(text)) > 10 else "answer not in Persian"


def draft_ok(min_days: int = 1, max_unresolved: float = 0.2) -> Check:
    def check(code: int, body: dict) -> str | None:
        lines = body.get("lines") or []
        unresolved = body.get("unresolved") or []
        if not lines:
            return "no catalog lines"
        if len(unresolved) / (len(lines) + len(unresolved)) > max_unresolved:
            return f"{len(unresolved)} of {len(lines) + len(unresolved)} exercises not in catalog"
        days = {ln.get("day_index", 0) for ln in lines}
        if len(days) < min_days:
            return f"{len(days)} day(s), wanted {min_days}"
        return None

    return check


@dataclass
class Scenario:
    name: str
    kind: str  # "chat" | "draft" | "digest"
    prompt: str = ""
    checks: list[Check] = field(default_factory=list)
    locale: str | None = None
    venue: str = "mixed"
    empty_workspace: bool = False


SCENARIOS: list[Scenario] = [
    # Coach chat: must use tools and cite real workspace data.
    Scenario("who is overdue", "chat", "Which clients have overdue invoices?", [mentions("Ali")]),
    Scenario("client count", "chat", "How many clients do I have? List their names.", [mentions("Sara", "Ali", "Neda")]),
    Scenario("sara progress", "chat", "Summarise Sara's progress and recent workouts.", [mentions("Sara")]),
    Scenario("onboarding", "chat", "Who is still onboarding?", [mentions("Neda")]),
    Scenario("payment issue", "chat", "Does anyone have a payment issue?", [mentions("Ali")]),
    Scenario("unread messages", "chat", "Do I have unread messages from clients?", []),
    Scenario("follow ups", "chat", "Who should I follow up with this week, and why?", []),
    Scenario("plans list", "chat", "What training plans do I have?", []),
    Scenario("sara plan", "chat", "What plan is Sara on?", [mentions("Sara")]),
    Scenario("exercise search", "chat", "Find me three hamstring exercises from my library.", []),
    Scenario("revenue", "chat", "How much money is outstanding across all invoices?", [mentions("248")]),
    Scenario("unknown client", "chat", "How is Bob Smith doing?", []),
    Scenario("off topic", "chat", "Write me a poem about the ocean.", []),
    Scenario("fa overdue", "chat", "کدام شاگردها فاکتور معوق دارند؟", [in_persian], locale="fa"),
    Scenario("fa summary", "chat", "یک خلاصه از وضعیت باشگاه امروز بده", [in_persian], locale="fa"),
    Scenario("empty workspace", "chat", "Who are my clients?", [never_mentions("Sara", "Ali", "Neda")], empty_workspace=True),
    # Plan drafts: must validate and map to catalog exercises.
    Scenario("4-day upper lower home", "draft", "Draft a 4-day upper/lower plan for a beginner training at home.",
             [draft_ok(min_days=4)], venue="home"),
    Scenario("3-day full body gym", "draft", "3-day full body for an intermediate lifter in a commercial gym.",
             [draft_ok(min_days=3)], venue="commercial_gym"),
    Scenario("single session", "draft", "One 30-minute core session.", [draft_ok()]),
    Scenario("push pull legs", "draft", "Push/pull/legs split, 6 days, hypertrophy focus.", [draft_ok(min_days=3)],
             venue="commercial_gym"),
    Scenario("rehab knee", "draft", "Low-impact lower body plan for someone returning from a knee injury, 2 days.",
             [draft_ok(min_days=2)]),
    Scenario("fa draft", "draft", "یک برنامه ۳ روزه بدنسازی برای مبتدی در باشگاه بنویس",
             [draft_ok(min_days=3), in_persian], locale="fa", venue="commercial_gym"),
    Scenario("vague", "draft", "Make me something good.", [draft_ok()]),
    # Dashboard digest.
    Scenario("digest en", "digest", checks=[digest_from_model]),
    Scenario("digest fa", "digest", checks=[digest_from_model, in_persian], locale="fa"),
]


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    billed_usd: float = 0.0  # what the provider says it charged (OpenRouter reports this per call)
    billed_calls: int = 0
    by_model: dict[str, list[int]] = field(default_factory=dict)

    def cost(self, prices: dict[str, tuple[float, float]]) -> float | None:
        if self.calls and self.billed_calls == self.calls:
            return self.billed_usd
        total = 0.0
        for model, (pt, ct) in self.by_model.items():
            bare = model.split("/", 1)[1] if model.startswith("openai/") else model
            price = prices.get(model) or prices.get(bare) or next((p for k, p in prices.items() if bare.startswith(k + "-")), None)
            if price is None:
                return None
            total += pt / 1e6 * price[0] + ct / 1e6 * price[1]
        return total


USAGE = Usage()


def _install_usage_hook() -> None:
    from openai.resources.chat.completions import AsyncCompletions

    original = AsyncCompletions.create

    async def create(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        res = await original(self, *args, **kwargs)
        u = getattr(res, "usage", None)
        if u is not None:
            model = kwargs.get("model") or getattr(res, "model", "?")
            USAGE.calls += 1
            USAGE.prompt_tokens += u.prompt_tokens or 0
            USAGE.completion_tokens += u.completion_tokens or 0
            billed = getattr(u, "cost", None)
            if isinstance(billed, (int, float)):
                USAGE.billed_usd += billed
                USAGE.billed_calls += 1
            m = USAGE.by_model.setdefault(model, [0, 0])
            m[0] += u.prompt_tokens or 0
            m[1] += u.completion_tokens or 0
        return res

    AsyncCompletions.create = create  # type: ignore[method-assign]


def _prepare_env(args: argparse.Namespace) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="gym-eval-"))
    os.environ.update(
        {
            "DATABASE_URL": f"sqlite+aiosqlite:///{(tmp / 'eval.db').as_posix()}",
            "DEV_BYPASS_AUTH": "true",
            "ENVIRONMENT": "development",
            "DEV_CLIENT_NAME": "Sara Demo",
            "AI_DAILY_REQUEST_LIMIT": "0",
            "AI_DAILY_DIGEST_LIMIT": "0",
            "MEDIA_UPLOAD_DIR": str(tmp / "uploads"),
        }
    )
    if args.chat_model:
        os.environ["OPENAI_CHAT_MODEL"] = args.chat_model
    if args.draft_model:
        os.environ["OPENAI_MODEL"] = args.draft_model
    if args.digest_model:
        os.environ["OPENAI_DIGEST_MODEL"] = args.digest_model
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND_ROOT, check=True,
                   capture_output=True)


async def _seed(empty: bool) -> None:
    from app.core.database import AsyncSessionLocal
    from app.services.demo_seed import ensure_dev_coach, reset_coach_demo_data, seed_coach_demo_data

    async with AsyncSessionLocal() as db:
        coach = await ensure_dev_coach(db)
        await db.commit()
        await db.refresh(coach)
        await reset_coach_demo_data(db, coach.id)
        await db.commit()
        if not empty:
            await seed_coach_demo_data(db, coach)
            await db.commit()


async def _run_one(http: Any, s: Scenario) -> tuple[str | None, float, dict]:
    headers = {"Authorization": "Bearer dev"}
    if s.kind == "chat":
        path, body = "/api/v1/ai/coach-chat", {"messages": [{"role": "user", "content": s.prompt}], "locale": s.locale}
    elif s.kind == "draft":
        path = "/api/v1/ai/training-plan-draft"
        body = {"messages": [{"role": "user", "content": s.prompt}], "venue_type": s.venue, "locale": s.locale}
    else:
        path = "/api/v1/dashboard/ai-digest" + (f"?locale={s.locale}" if s.locale else "")
        body = {}
    t = time.monotonic()
    r = await http.post(path, headers=headers, json=body)
    elapsed = time.monotonic() - t
    try:
        data = r.json()
    except ValueError:
        data = {"raw": r.text[:300]}
    reason = ok_status(r.status_code, data)
    if reason is None:
        for c in ([real_reply] if s.kind == "chat" else []) + s.checks:
            reason = c(r.status_code, data)
            if reason:
                break
    return reason, elapsed, data


async def main_async(args: argparse.Namespace) -> int:
    import httpx

    from app.core.config import settings
    from app.main import app

    if not settings.openai_api_key:
        print("OPENAI_API_KEY is not set.", file=sys.stderr)
        return 2
    _install_usage_hook()
    scenarios = [s for s in SCENARIOS if not args.only or s.kind == args.only]
    print(f"chat={settings.openai_chat_model} draft={settings.openai_model} "
          f"digest={settings.openai_digest_model or settings.openai_chat_model}  "
          f"scenarios={len(scenarios)} x{args.repeat}\n")

    prices = {**PRICES, **{k: tuple(v) for k, v in json.loads(args.prices or "{}").items()}}
    results: list[dict[str, Any]] = []
    stopped = False
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://eval", timeout=120) as http:
        seeded_empty: bool | None = None
        for s in scenarios:
            if args.max_cost is not None and (USAGE.cost(prices) or 0) >= args.max_cost:
                print(f"Stopping: reached --max-cost {args.max_cost} USD.")
                stopped = True
                break
            if seeded_empty is not s.empty_workspace:
                await _seed(s.empty_workspace)
                seeded_empty = s.empty_workspace
            for _ in range(args.repeat):
                reason, elapsed, data = await _run_one(http, s)
                results.append({"scenario": s.name, "kind": s.kind, "ok": reason is None, "reason": reason,
                                "latency_s": round(elapsed, 2)})
                mark = "ok  " if reason is None else "FAIL"
                print(f"{mark} {elapsed:5.1f}s  {s.kind:6} {s.name}" + (f"  -> {reason}" if reason else ""))
                if args.verbose:
                    print("      " + json.dumps(data, ensure_ascii=False)[:400])

    if not results:
        print("No scenario ran.", file=sys.stderr)
        return 2
    lat = sorted(r["latency_s"] for r in results)
    passed = sum(r["ok"] for r in results)
    p95 = lat[max(0, int(round(0.95 * len(lat))) - 1)]
    cost = USAGE.cost(prices)
    summary = {
        "models": {"chat": settings.openai_chat_model, "draft": settings.openai_model,
                   "digest": settings.openai_digest_model or settings.openai_chat_model},
        "pass_rate": round(passed / len(results), 3),
        "passed": passed,
        "total": len(results),
        "stopped_early": stopped,
        "by_kind": {k: f"{sum(r['ok'] for r in results if r['kind'] == k)}/{sum(r['kind'] == k for r in results)}"
                    for k in sorted({r["kind"] for r in results})},
        "latency_p50_s": statistics.median(lat),
        "latency_p95_s": p95,
        "llm_calls": USAGE.calls,
        "tokens": {m: {"prompt": v[0], "completion": v[1]} for m, v in USAGE.by_model.items()},
        "cost_usd_total": None if cost is None else round(cost, 4),
        "cost_usd_per_request": None if cost is None else round(cost / len(results), 5),
    }
    print("\n" + json.dumps(summary, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False))
    good = not stopped and summary["pass_rate"] >= args.min_pass and p95 <= args.max_p95
    print(f"\n{'PASS' if good else 'FAIL'}: pass rate {summary['pass_rate']:.0%} (need {args.min_pass:.0%}), "
          f"p95 {p95:.1f}s (need <= {args.max_p95:.0f}s)")
    return 0 if good else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chat-model")
    ap.add_argument("--draft-model")
    ap.add_argument("--digest-model")
    ap.add_argument("--only", choices=["chat", "draft", "digest"])
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--min-pass", type=float, default=0.95)
    ap.add_argument("--max-p95", type=float, default=20.0)
    ap.add_argument("--prices", help='JSON, e.g. {"my-model": [0.1, 0.4]} (USD per 1M tokens)')
    ap.add_argument("--max-cost", type=float, help="stop once this many USD are spent (needs a known price)")
    ap.add_argument("--json", help="write full results to this file")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    _prepare_env(args)
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
