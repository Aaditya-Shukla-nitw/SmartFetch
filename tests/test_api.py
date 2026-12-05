"""Integration tests for FastAPI endpoints."""

from __future__ import annotations

from pathlib import Path
import httpx
import pytest

from sfs.api.app import create_app
from sfs.container import SfsContainer


@pytest.mark.asyncio
async def test_fastapi_endpoints_end_to_end(
    test_container: SfsContainer, sample_images_dir: dict[str, Path]
) -> None:
    app = create_app(
        container=test_container,
        start_watcher=False,
        reconcile_on_start=False,
    )
    app.state.container = test_container

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_health = await client.get("/api/health")
        assert r_health.status_code == 200

        r_add = await client.post(
            "/api/roots",
            json={"path": str(sample_images_dir["root"]), "recursive": True, "index_immediately": True},
        )
        assert r_add.status_code == 200
        assert r_add.json()["sync_summary"]["indexed"] == 3

        r_status = await client.get("/api/status")
        assert r_status.status_code == 200
        st = r_status.json()
        assert st["total_indexed_files"] == 3
        assert st["total_unique_contents"] == 3

        r_search = await client.post("/api/search", json={"query": "a guy in a suit", "limit": 3})
        assert r_search.status_code == 200
        top = r_search.json()["results"][0]
        assert top["filename"] == "DSC_002.png"

        r_detail = await client.get(f"/api/files/{top['file_id']}")
        assert r_detail.status_code == 200
        assert r_detail.json()["file"]["id"] == top["file_id"]

        # GUI static HTML, JS, CSS, thumbnail, and full-image preview endpoints
        r_index = await client.get("/")
        assert r_index.status_code == 200
        assert "NextGenFS" in r_index.text

        r_js = await client.get("/static/app.js")
        assert r_js.status_code == 200

        r_thumb = await client.get(f"/api/files/{top['file_id']}/thumbnail?size=160")
        assert r_thumb.status_code == 200
        assert r_thumb.headers["content-type"] == "image/jpeg"
        assert len(r_thumb.content) > 200

        r_img = await client.get(f"/api/files/{top['file_id']}/image")
        assert r_img.status_code == 200
        assert len(r_img.content) > 200
