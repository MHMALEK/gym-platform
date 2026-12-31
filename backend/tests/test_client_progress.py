"""Clients log measurements and private photos; their coach can view them, nobody else can."""

import io
from datetime import date, timedelta

import httpx
import pytest
from PIL import Image

from app.core.config import settings
from app.services import private_photos, supabase_storage
from app.services.supabase_storage import StorageError
from tests.conftest import create_portal_client

TODAY = date.today().isoformat()


def photo_bytes(fmt="JPEG", size=(64, 48), exif=None) -> bytes:
    buf = io.BytesIO()
    kwargs = {"exif": exif} if exif else {}
    Image.new("RGB", size, (200, 80, 40)).save(buf, fmt, **kwargs)
    return buf.getvalue()


async def log(http, client, **body):
    return await http.post("/client/progress/entries", headers=client.headers, json={"recorded_on": TODAY, **body})


async def upload(http, client, data=None, **form):
    return await http.post(
        "/client/progress/photos",
        headers=client.headers,
        data={"taken_on": TODAY, "pose": "front", **form},
        files={"file": ("me.jpg", photo_bytes() if data is None else data, "image/jpeg")},
    )


async def profile_weight(http, client):
    return (await http.get("/client/me", headers=client.headers)).json()["weight_kg"]


async def test_log_edit_delete_and_coach_view(http, coach, portal_client):
    old = (date.today() - timedelta(days=30)).isoformat()
    first = await log(http, portal_client, recorded_on=old, weight_kg=82.5, waist_cm=91)
    assert first.status_code == 201, first.text
    second = await log(http, portal_client, weight_kg=80.25, notes="  Good month  ")
    assert second.json()["notes"] == "Good month"
    assert await profile_weight(http, portal_client) == 80.25

    seen = (await http.get(f"/clients/{portal_client.id}/progress", headers=coach.headers)).json()
    assert [e["weight_kg"] for e in seen["entries"]] == [80.25, 82.5]
    assert seen["entries"][1]["waist_cm"] == 91

    url = f"/client/progress/entries/{second.json()['id']}"
    r = await http.patch(url, headers=portal_client.headers, json={"weight_kg": 79.9})
    assert r.json()["weight_kg"] == 79.9 and r.json()["notes"] == "Good month"
    assert await profile_weight(http, portal_client) == 79.9
    r = await http.patch(url, headers=portal_client.headers, json={"weight_kg": None})
    assert r.status_code == 422
    assert (await http.delete(url, headers=portal_client.headers)).status_code == 204
    assert await profile_weight(http, portal_client) == 82.5


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"notes": "only text"},
        {"weight_kg": 5},
        {"waist_cm": 1000},
        {"weight_kg": 80, "recorded_on": (date.today() + timedelta(days=3)).isoformat()},
    ],
)
async def test_bad_entries_are_refused(http, portal_client, body):
    assert (await log(http, portal_client, **body)).status_code == 422


async def test_photo_round_trip_strips_metadata_and_is_not_public(http, coach, portal_client):
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (52.0, 22.0, 0.0)}  # GPS
    exif[0x010F] = "PhoneMaker"
    raw = photo_bytes(exif=exif)
    assert b"PhoneMaker" in raw

    r = await upload(http, portal_client, raw, pose="side")
    assert r.status_code == 201, r.text
    assert set(r.json()) == {"id", "taken_on", "pose"}  # no storage path or URL leaks
    pid = r.json()["id"]

    for url, headers in (
        (f"/client/progress/photos/{pid}/image", portal_client.headers),
        (f"/clients/{portal_client.id}/progress/photos/{pid}/image", coach.headers),
    ):
        img = await http.get(url, headers=headers)
        assert img.status_code == 200
        assert img.headers["content-type"] == "image/jpeg"
        assert "no-store" in img.headers["cache-control"]
        assert not Image.open(io.BytesIO(img.content)).getexif()
        assert (await http.get(url)).status_code == 401

    # Kept out of the directory the dev server publishes at /uploads.
    stored = list(settings.private_upload_dir.rglob("*.jpg"))
    assert stored and not settings.private_upload_dir.is_relative_to(settings.media_upload_dir)

    assert (await http.delete(f"/client/progress/photos/{pid}", headers=portal_client.headers)).status_code == 204
    assert not list((settings.private_upload_dir / "clients" / str(portal_client.id)).glob("*"))


async def test_large_photo_is_shrunk_and_png_accepted(http, portal_client):
    pid = (await upload(http, portal_client, photo_bytes("PNG", (3000, 2000)))).json()["id"]
    img = await http.get(f"/client/progress/photos/{pid}/image", headers=portal_client.headers)
    assert Image.open(io.BytesIO(img.content)).size == (1600, 1067)


async def test_bad_photos_are_refused(http, portal_client, monkeypatch):
    assert (await upload(http, portal_client, b"<html>not a photo</html>")).status_code == 400
    assert (await upload(http, portal_client, photo_bytes()[:200])).status_code == 400
    assert (await upload(http, portal_client, photo_bytes("GIF"))).status_code == 400
    assert (await upload(http, portal_client, b"x" * (private_photos.MAX_UPLOAD_BYTES + 1))).status_code == 413
    assert (await upload(http, portal_client, pose="nude")).status_code == 422
    monkeypatch.setattr(private_photos, "MAX_PIXELS", 100)
    assert (await upload(http, portal_client)).status_code == 400


async def test_nobody_else_can_see_or_change_progress(http, coach, other_coach, portal_client):
    bob = await create_portal_client(http, coach, name="Bob")
    entry = (await log(http, portal_client, weight_kg=70)).json()["id"]
    photo = (await upload(http, portal_client)).json()["id"]

    # Another client of the same coach.
    h = bob.headers
    assert (await http.get("/client/progress", headers=h)).json()["entries"] == []
    assert (await http.patch(f"/client/progress/entries/{entry}", headers=h, json={"weight_kg": 60})).status_code == 404
    assert (await http.delete(f"/client/progress/entries/{entry}", headers=h)).status_code == 404
    assert (await http.get(f"/client/progress/photos/{photo}/image", headers=h)).status_code == 404
    assert (await http.delete(f"/client/progress/photos/{photo}", headers=h)).status_code == 404
    # Coach asking for the photo under the wrong client.
    assert (await http.get(f"/clients/{bob.id}/progress/photos/{photo}/image", headers=coach.headers)).status_code == 404
    # Another coach, and a client on the coach route.
    for headers, status in ((other_coach.headers, 404), (h, 403)):
        base = f"/clients/{portal_client.id}/progress"
        assert (await http.get(base, headers=headers)).status_code == status
        assert (await http.get(f"{base}/photos/{photo}/image", headers=headers)).status_code == status


async def test_deleting_the_client_deletes_their_photo_files(http, coach, portal_client):
    await log(http, portal_client, weight_kg=70)
    await upload(http, portal_client)
    folder = settings.private_upload_dir / "clients" / str(portal_client.id)
    assert list(folder.glob("*.jpg"))
    assert (await http.delete(f"/clients/{portal_client.id}", headers=coach.headers)).status_code == 204
    assert not list(folder.glob("*.jpg"))


async def test_photo_is_kept_when_storage_cannot_delete_it(http, coach, portal_client, monkeypatch):
    pid = (await upload(http, portal_client)).json()["id"]

    async def fail(*_):
        raise StorageError("down")

    monkeypatch.setattr(private_photos, "remove", fail)
    assert (await http.delete(f"/client/progress/photos/{pid}", headers=portal_client.headers)).status_code == 502
    assert (await http.delete(f"/clients/{portal_client.id}", headers=coach.headers)).status_code == 502
    photos = (await http.get("/client/progress", headers=portal_client.headers)).json()["photos"]
    assert [p["id"] for p in photos] == [pid]


async def test_photos_are_off_in_the_shared_demo(http, portal_client, monkeypatch):
    monkeypatch.setattr(settings, "demo_auto_seed", True)
    assert (await upload(http, portal_client)).status_code == 409
    assert (await http.get("/client/progress", headers=portal_client.headers)).json()["photos_enabled"] is False


@pytest.fixture
def supabase(monkeypatch):
    """Minimal Supabase Storage behind the real REST client code."""
    state = {"public": False, "objects": {}, "calls": []}

    async def fake_request(method, url, headers=None, **kw):
        path = url.split("/storage/v1", 1)[1]
        state["calls"].append((method, path))
        if path == "/bucket":
            assert kw["json"]["public"] is False
            return httpx.Response(200, json={})
        if path == "/bucket/client-photos":
            return httpx.Response(200, json={"public": state["public"]})
        if method == "DELETE":
            for p in kw["json"]["prefixes"]:
                state["objects"].pop(p, None)
            return httpx.Response(200, json=[])
        if method == "POST":
            state["objects"][path.removeprefix("/object/client-photos/")] = kw["content"]
            return httpx.Response(200, json={})
        data = state["objects"].get(path.removeprefix("/object/authenticated/client-photos/"))
        return httpx.Response(200, content=data) if data else httpx.Response(400, json={})

    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "service-role")
    monkeypatch.setattr(supabase_storage, "_request", fake_request)
    monkeypatch.setattr(supabase_storage, "_private_bucket_ready", False)
    return state


async def test_supabase_photos_use_the_private_bucket(http, portal_client, supabase):
    pid = (await upload(http, portal_client)).json()["id"]
    assert len(supabase["objects"]) == 1
    img = await http.get(f"/client/progress/photos/{pid}/image", headers=portal_client.headers)
    assert img.status_code == 200 and img.content.startswith(b"\xff\xd8")
    assert (await http.delete(f"/client/progress/photos/{pid}", headers=portal_client.headers)).status_code == 204
    assert supabase["objects"] == {}


async def test_public_bucket_is_refused(http, portal_client, supabase):
    supabase["public"] = True
    assert (await upload(http, portal_client)).status_code == 502
    assert supabase["objects"] == {}


async def test_client_edits_own_profile(http, coach, portal_client):
    r = await http.patch(
        "/client/me",
        headers=portal_client.headers,
        json={"name": " Sara ", "phone": "+98 912", "height_cm": 171.5, "goal": "5k run", "status": "archived", "email": "x@y.z"},
    )
    assert r.status_code == 200, r.text
    me = r.json()
    assert (me["name"], me["phone"], me["height_cm"], me["goal"]) == ("Sara", "+98 912", 171.5, "5k run")
    assert me["status"] == "active" and me["email"] != "x@y.z"
    c = (await http.get(f"/clients/{portal_client.id}", headers=coach.headers)).json()["client"]
    assert c["name"] == "Sara" and c["goal"] == "5k run"

    r = await http.patch("/client/me", headers=portal_client.headers, json={"phone": ""})
    assert r.json()["phone"] is None and r.json()["name"] == "Sara"
    for bad in ({"name": "  "}, {"height_cm": 5}):
        assert (await http.patch("/client/me", headers=portal_client.headers, json=bad)).status_code == 422


async def test_paused_client_cannot_use_progress_or_profile(http, coach, portal_client):
    await http.patch(f"/clients/{portal_client.id}", headers=coach.headers, json={"status": "inactive"})
    assert (await http.get("/client/progress", headers=portal_client.headers)).status_code == 403
    assert (await log(http, portal_client, weight_kg=70)).status_code == 403
    assert (await upload(http, portal_client)).status_code == 403
    assert (await http.patch("/client/me", headers=portal_client.headers, json={"name": "X"})).status_code == 403
