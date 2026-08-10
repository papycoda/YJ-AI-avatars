import io

from fastapi.testclient import TestClient
from PIL import Image

from config import Settings
from main import create_app


def image_bytes(image_format: str, color: str = "navy") -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (8, 8), color=color).save(output, format=image_format)
    return output.getvalue()


def build_client(tmp_path, *, max_upload_bytes: int = 1024 * 1024) -> TestClient:
    settings = Settings(
        _env_file=None,
        storage_backend="filesystem",
        avatar_dir=tmp_path,
        max_upload_bytes=max_upload_bytes,
        cors_origins="http://localhost:3000",
    )
    return TestClient(create_app(settings_override=settings))


def test_picture_crud_uses_one_storage_contract(tmp_path):
    png = image_bytes("PNG")
    replacement = image_bytes("PNG", color="green")

    with build_client(tmp_path) as client:
        response = client.post(
            "/pictures/",
            files={"picture": ("avatar.png", png, "image/png")},
        )
        assert response.status_code == 201
        created = response.json()
        assert created["filename"] == "avatar.png"
        assert created["content_type"] == "image/png"
        assert created["size_bytes"] == len(png)
        assert len(created["sha256"]) == 64

        duplicate = client.post(
            "/pictures/",
            files={"picture": ("avatar.png", png, "image/png")},
        )
        assert duplicate.status_code == 409

        listing = client.get("/pictures/")
        assert listing.status_code == 200
        assert [item["filename"] for item in listing.json()["items"]] == ["avatar.png"]

        fetched = client.get("/pictures/avatar.png")
        assert fetched.status_code == 200
        assert fetched.headers["content-type"] == "image/png"
        assert fetched.content == png

        updated = client.put(
            "/pictures/avatar.png",
            files={"picture": ("replacement.png", replacement, "image/png")},
        )
        assert updated.status_code == 200
        assert updated.json()["sha256"] != created["sha256"]
        assert updated.json()["created_at"] == created["created_at"]

        deleted = client.delete("/pictures/avatar.png")
        assert deleted.status_code == 204
        assert client.get("/pictures/avatar.png").status_code == 404
        assert client.delete("/pictures/avatar.png").status_code == 404


def test_upload_security_checks_filename_mime_bytes_and_size(tmp_path):
    png = image_bytes("PNG")
    jpeg = image_bytes("JPEG")

    with build_client(tmp_path) as client:
        unsafe = client.post(
            "/pictures/",
            files={"picture": ("../avatar.png", png, "image/png")},
        )
        assert unsafe.status_code == 400

        wrong_type = client.post(
            "/pictures/",
            files={"picture": ("avatar.png", png, "application/octet-stream")},
        )
        assert wrong_type.status_code == 415

        spoofed = client.post(
            "/pictures/",
            files={"picture": ("avatar.png", jpeg, "image/jpeg")},
        )
        assert spoofed.status_code == 415

        invalid = client.post(
            "/pictures/",
            files={"picture": ("avatar.png", b"not an image", "image/png")},
        )
        assert invalid.status_code == 415

    with build_client(tmp_path / "limited", max_upload_bytes=16) as client:
        oversized = client.post(
            "/pictures/",
            files={"picture": ("avatar.png", png, "image/png")},
        )
        assert oversized.status_code == 413


def test_health_reports_configured_backend(tmp_path):
    with build_client(tmp_path) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "storage_backend": "filesystem"}


def test_avatar_studio_and_assets_are_served(tmp_path):
    with build_client(tmp_path) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "YJ Avatar Studio" in response.text
        assert 'src="/ui/app.js"' in response.text
        assert client.get("/ui/app.css").status_code == 200
        assert client.get("/ui/app.js").status_code == 200
