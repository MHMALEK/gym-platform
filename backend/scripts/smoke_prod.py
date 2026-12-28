"""End-to-end smoke test against a live deployment with real Supabase Auth.

Walks the launch checklist: coach sign-in -> site publish -> invite code -> client
signup -> assign plan -> client sees it and logs a workout -> invoice -> mark paid
-> AI chat and plan draft. The smoke client is deleted at the end; the smoke coach
is kept and reused, so its email must be in COACH_SIGNUP_ALLOWLIST.

    BASE_URL=https://... SUPABASE_URL=https://<ref>.supabase.co \
    SUPABASE_ANON_KEY=... SUPABASE_SERVICE_ROLE_KEY=... \
    SMOKE_COACH_EMAIL=smoke@example.com \
    python scripts/smoke_prod.py [--no-ai]

Exit code 0 when every step passes.
"""

from __future__ import annotations

import os
import secrets
import sys
import time
from datetime import date, timedelta

import httpx

BASE = os.environ["BASE_URL"].rstrip("/")
API = f"{BASE}/api/v1"
SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
ANON = os.environ["SUPABASE_ANON_KEY"]
SERVICE = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
COACH_EMAIL = os.environ["SMOKE_COACH_EMAIL"]
SLUG = os.environ.get("SMOKE_SITE_SLUG", "smoke-test-coach")
RUN_AI = "--no-ai" not in sys.argv

http = httpx.Client(timeout=90)
admin_headers = {"apikey": SERVICE, "Authorization": f"Bearer {SERVICE}"}
failures: list[str] = []


def step(name: str, ok: bool, detail: str = "") -> bool:
    print(f"{'ok  ' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)
    return ok


def ensure_user(email: str, password: str) -> str:
    """Create a confirmed Supabase user, or reset the password of an existing one. Returns its id."""
    r = http.post(
        f"{SB_URL}/auth/v1/admin/users",
        headers=admin_headers,
        json={"email": email, "password": password, "email_confirm": True},
    )
    if r.status_code in (200, 201):
        return r.json()["id"]
    page = 1
    while True:
        r = http.get(f"{SB_URL}/auth/v1/admin/users", headers=admin_headers, params={"page": page, "per_page": 200})
        r.raise_for_status()
        users = r.json().get("users", [])
        for u in users:
            if (u.get("email") or "").lower() == email.lower():
                http.put(
                    f"{SB_URL}/auth/v1/admin/users/{u['id']}", headers=admin_headers, json={"password": password}
                ).raise_for_status()
                return u["id"]
        if len(users) < 200:
            raise RuntimeError(f"Could not create or find user {email}")
        page += 1


def sign_in(email: str, password: str) -> dict[str, str]:
    r = http.post(
        f"{SB_URL}/auth/v1/token",
        params={"grant_type": "password"},
        headers={"apikey": ANON},
        json={"email": email, "password": password},
    )
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def main() -> int:
    t0 = time.monotonic()

    # Security basics first.
    r = http.get(f"{BASE}/login")
    step("login page has no dev login", r.status_code == 200 and "dev login" not in r.text.lower())
    r = http.get(f"{SB_URL}/rest/v1/coaches", params={"select": "id", "limit": 1}, headers={"apikey": ANON})
    step("anon key cannot read tables", r.status_code != 200 or r.json() == [], f"{r.status_code}")

    coach_pw = secrets.token_urlsafe(24)
    ensure_user(COACH_EMAIL, coach_pw)
    coach = sign_in(COACH_EMAIL, coach_pw)
    r = http.post(f"{API}/auth/bootstrap", headers=coach)
    if not step("coach sign-in + bootstrap", r.status_code == 200, r.text[:200]):
        return 1

    r = http.patch(f"{API}/me/site", headers=coach, json={"public_slug": SLUG, "site_published": True})
    step("publish coach site", r.status_code == 200, r.text[:200])
    invite = r.json().get("invite_code") if r.status_code == 200 else None
    r = http.get(f"{API}/public/site/{SLUG}")
    step("public site visible", r.status_code == 200, r.text[:200])
    step("coach page renders (QR target)", http.get(f"{BASE}/c/{SLUG}").status_code == 200)

    client_email = f"smoke+{secrets.token_hex(4)}@{COACH_EMAIL.split('@', 1)[1]}"
    client_pw = secrets.token_urlsafe(24)
    client_uid = ensure_user(client_email, client_pw)
    client_id = None
    try:
        cl = sign_in(client_email, client_pw)
        r = http.post(f"{API}/auth/client/bootstrap", headers=cl, json={"invite_code": invite, "name": "Smoke Client"})
        if not step("client signup with invite code", r.status_code == 200 and r.json()["created"], r.text[:200]):
            return 1
        client_id = r.json()["id"]

        r = http.post(
            f"{API}/training-plans",
            headers=coach,
            json={"name": "Smoke plan", "days": [{"title": "Day 1"}]},
        )
        plan_id = r.json().get("id") if r.status_code == 201 else None
        step("create plan", plan_id is not None, r.text[:200])
        r = http.post(f"{API}/training-plans/{plan_id}/assign", headers=coach, json={"client_ids": [client_id]})
        step("assign plan to client", r.status_code == 200, r.text[:200])

        r = http.get(f"{API}/client/me", headers=cl)
        step("client sees plan", r.status_code == 200 and r.json().get("coaching_plan") is not None, r.text[:200])
        r = http.post(
            f"{API}/client/training/sessions",
            headers=cl,
            json={"started_at": f"{date.today()}T10:00:00", "notes": "smoke", "entries": []},
        )
        step("client logs a workout", r.status_code == 201, r.text[:200])

        due = (date.today() + timedelta(days=7)).isoformat()
        r = http.post(
            f"{API}/invoices",
            headers=coach,
            json={"client_id": client_id, "amount": "1.00", "currency": "USD", "due_date": due},
        )
        inv_id = r.json().get("id") if r.status_code == 201 else None
        step("create invoice", inv_id is not None, r.text[:200])
        r = http.patch(f"{API}/invoices/{inv_id}", headers=coach, json={"status": "paid"})
        step("mark invoice paid", r.status_code == 200, r.text[:200])
        r = http.get(f"{API}/client/invoices/{inv_id}", headers=cl)
        step("client sees paid invoice", r.status_code == 200 and r.json().get("status") == "paid", r.text[:200])

        if RUN_AI:
            r = http.post(
                f"{API}/ai/coach-chat",
                headers=coach,
                json={"messages": [{"role": "user", "content": "How many clients do I have?"}]},
            )
            step("AI coach chat", r.status_code == 200 and r.json().get("message"), r.text[:200])
            r = http.post(
                f"{API}/ai/training-plan-draft",
                headers=coach,
                json={"messages": [{"role": "user", "content": "3-day beginner full body plan at home"}]},
            )
            step("AI plan draft", r.status_code == 200, r.text[:200])
        if plan_id:
            http.delete(f"{API}/training-plans/{plan_id}", headers=coach)
    finally:
        if client_id:
            r = http.delete(f"{API}/clients/{client_id}", headers=coach)
            step("cleanup: delete smoke client", r.status_code in (200, 204), r.text[:200])
        http.delete(f"{SB_URL}/auth/v1/admin/users/{client_uid}", headers=admin_headers)
        http.patch(f"{API}/me/site", headers=coach, json={"site_published": False})

    print(f"\n{'PASSED' if not failures else f'FAILED: {len(failures)} step(s)'} in {time.monotonic() - t0:.0f}s")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
