"""Tests for saved semantic Collections (repository & /api/vfolders)."""

from __future__ import annotations

import httpx
import pytest

from sfs.api.app import create_app
from sfs.container import SfsContainer


def test_collections_repository_crud(test_container: SfsContainer) -> None:
    vf = test_container.vfolder_repo.upsert_folder("Suits", "a guy in a suit", top_k=15)
    assert vf.name == "Suits"
    assert vf.query == "a guy in a suit"
    assert vf.top_k == 15

    # Updating the same name overwrites query and top_k
    updated = test_container.vfolder_repo.upsert_folder("Suits", "formal suit portrait", top_k=30)
    assert updated.id == vf.id
    assert updated.query == "formal suit portrait"
    assert updated.top_k == 30

    assert len(test_container.vfolder_repo.list_folders()) == 1
    assert test_container.vfolder_repo.delete_by_name("Suits") is True
    assert test_container.vfolder_repo.list_folders() == []


@pytest.mark.asyncio
async def test_vfolders_api_crud(test_container: SfsContainer) -> None:
    app = create_app(container=test_container, start_watcher=False, reconcile_on_start=False)
    app.state.container = test_container

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_create = await client.post(
            "/api/vfolders",
            json={"name": "Suits", "query": "a guy in a suit", "top_k": 20},
        )
        assert r_create.status_code == 200
        vf = r_create.json()
        assert vf["name"] == "Suits" and vf["top_k"] == 20

        r_list = await client.get("/api/vfolders")
        assert r_list.status_code == 200
        assert len(r_list.json()) == 1

        r_del = await client.delete(f"/api/vfolders/{vf['id']}")
        assert r_del.status_code == 200
        assert r_del.json()["removed"] is True
