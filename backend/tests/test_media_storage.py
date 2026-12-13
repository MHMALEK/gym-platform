"""Signed direct uploads to Supabase Storage, with Storage replaced by an in-memory fake."""

import pytest

from app.core.config import settings
from app.services import supabase_storage
from app.services.supabase_storage import ObjectInfo

MB = 1024 * 1024


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, ObjectInfo] = {}
        self.signed: list[str] = []
        self.deleted: list[str] = []

    async def create_signed_upload(self, path: str) -> tuple[str, str]:
        self.signed.append(path)
        return f"https://proj.supabase.co/storage/v1/object/upload/sign/media/{path}?token=t", "t"

    async def object_info(self, path: str) -> ObjectInfo | None:
        return self.objects.get(path)

    async def delete_object(self, path: str) -> None:
        self.deleted.append(path)
        self.objects.pop(path, None)

    def put(self, path: str, size: int, content_type: str) -> None:
        """What the browser's PUT to the signed URL would do."""
        self.objects[path] = ObjectInfo(size=size, content_type=content_type)


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch) -> FakeStorage:
    fake = FakeStorage()
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "service-role")
    for name in ("create_signed_upload", "object_info", "delete_object"):
        monkeypatch.setattr(supabase_storage, name, getattr(fake, name))
    return fake


async def _upload(http, coach, storage: FakeStorage, size=2 * MB, ct="video/mp4", name="squat.mp4"):
    r = await http.post("/media/upload-url", headers=coach.headers, json={"content_type": ct, "byte_size": size})
    assert r.status_code == 200, r.text
    path = r.json()["path"]
    storage.put(path, size, ct)
    return await http.post("/media/complete", headers=coach.headers, json={"path": path, "original_filename": name})


async def test_config_reports_direct_upload(http, coach, storage):
    r = await http.get("/media/config", headers=coach.headers)
    assert r.json() == {"direct_upload": True, "max_bytes": settings.media_max_upload_bytes}


async def test_config_without_storage(http, coach):
    r = await http.get("/media/config", headers=coach.headers)
    assert r.json()["direct_upload"] is False
    r = await http.post("/media/upload-url", headers=coach.headers, json={"content_type": "image/png", "byte_size": 10})
    assert r.status_code == 409


async def test_upload_path_is_inside_coach_folder(http, coach, storage):
    r = await http.post("/media/upload-url", headers=coach.headers, json={"content_type": "image/png", "byte_size": 10})
    assert r.status_code == 200
    body = r.json()
    assert body["path"].startswith(f"coaches/{coach.id}/") and body["path"].endswith(".png")
    assert body["upload_url"].startswith("https://") and body["token"]


async def test_fifty_mb_video_registers_with_storage_metadata(http, coach, storage):
    r = await _upload(http, coach, storage, size=50 * MB)
    assert r.status_code == 201, r.text
    asset = r.json()
    assert asset["storage_provider"] == "supabase"
    assert asset["byte_size"] == 50 * MB
    assert asset["content_type"] == "video/mp4"
    assert asset["public_url"] == f"https://proj.supabase.co/storage/v1/object/public/media/{asset['storage_path']}"


@pytest.mark.parametrize(
    "payload,status",
    [
        ({"content_type": "application/pdf", "byte_size": 10}, 400),
        ({"content_type": "text/html", "byte_size": 10}, 400),
        ({"content_type": "video/mp4", "byte_size": 50 * MB + 1}, 413),
    ],
)
async def test_upload_url_rejects_bad_requests(http, coach, storage, payload, status):
    r = await http.post("/media/upload-url", headers=coach.headers, json=payload)
    assert r.status_code == status


async def test_cannot_register_another_coachs_object(http, coach, other_coach, storage):
    r = await http.post("/media/upload-url", headers=other_coach.headers, json={"content_type": "image/png", "byte_size": 10})
    path = r.json()["path"]
    storage.put(path, 10, "image/png")
    r = await http.post("/media/complete", headers=coach.headers, json={"path": path})
    assert r.status_code == 403


@pytest.mark.parametrize(
    "path",
    [
        "coaches/{id}/../1/abc.png",
        "coaches/{id}/nested/0123456789abcdef0123456789abcdef.png",
        "coaches/{id}",
        "other/{id}/0123456789abcdef0123456789abcdef.png",
    ],
)
async def test_complete_rejects_unexpected_paths(http, coach, storage, path):
    r = await http.post("/media/complete", headers=coach.headers, json={"path": path.format(id=coach.id)})
    assert r.status_code == 403


async def test_complete_requires_the_object_to_exist(http, coach, storage):
    r = await http.post("/media/upload-url", headers=coach.headers, json={"content_type": "image/png", "byte_size": 10})
    r = await http.post("/media/complete", headers=coach.headers, json={"path": r.json()["path"]})
    assert r.status_code == 404


async def test_type_comes_from_storage_not_the_client(http, coach, storage):
    """Declared image/png but Storage holds HTML: refused, and the object is removed."""
    r = await http.post("/media/upload-url", headers=coach.headers, json={"content_type": "image/png", "byte_size": 10})
    path = r.json()["path"]
    storage.put(path, 10, "text/html")
    r = await http.post("/media/complete", headers=coach.headers, json={"path": path})
    assert r.status_code == 400
    assert storage.deleted == [path]


async def test_complete_is_idempotent(http, coach, storage):
    first = await _upload(http, coach, storage)
    again = await http.post("/media/complete", headers=coach.headers, json={"path": first.json()["storage_path"]})
    assert again.status_code == 201
    assert again.json()["id"] == first.json()["id"]


async def test_removing_media_deletes_the_storage_object(http, coach, storage):
    asset = (await _upload(http, coach, storage)).json()
    ex = await http.post("/exercises", headers=coach.headers, json={"name": "Back squat"})
    assert ex.status_code == 201, ex.text
    ex_id = ex.json()["id"]
    link = await http.post(f"/exercises/{ex_id}/media", headers=coach.headers, json={"media_asset_id": asset["id"]})
    assert link.status_code == 201, link.text

    client_view = await http.get(f"/exercises/{ex_id}/media", headers=coach.headers)
    assert client_view.json()[0]["asset"]["public_url"] == asset["public_url"]

    r = await http.delete(f"/exercises/{ex_id}/media/{link.json()['id']}", headers=coach.headers)
    assert r.status_code == 204
    assert storage.deleted == [asset["storage_path"]]


async def test_disk_upload_is_refused_in_production(http, coach, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    r = await http.post("/media/upload", headers=coach.headers, files={"file": ("a.png", b"\x89PNG", "image/png")})
    assert r.status_code == 409
