"""Tests for saved virtual folders, SemanticTreeResolver (S:\\ & _search\\<query>), and /api/vfolders."""

from __future__ import annotations

from pathlib import Path
import httpx
import pytest

from sfs.api.app import create_app
from sfs.container import SfsContainer
from sfs.vfs.resolver import SemanticTreeResolver


def test_semantic_tree_resolver_saved_and_adhoc_folders(
    test_container: SfsContainer, sample_images_dir: dict[str, Path]
) -> None:
    test_container.pipeline.index_directory(sample_images_dir["root"])

    test_container.vfolder_repo.upsert_folder("Suits", "a guy in a suit", top_k=5)
    test_container.vfolder_repo.upsert_folder("Sunsets", "orange sunset beach", top_k=5)

    resolver = SemanticTreeResolver(
        vfolder_repo=test_container.vfolder_repo,
        search_engine=test_container.search_engine,
    )

    # 1. Root `\` lists saved semantic folders + `_search`
    root_entries = resolver.list_dir("\\")
    assert root_entries is not None
    names = {e.name for e in root_entries}
    assert {"Suits", "Sunsets", "_search"}.issubset(names)

    # 2. `\Suits` lists ranked matches with the suit photo at #1 (`01_DSC_002.png`)
    suit_entries = resolver.list_dir("\\Suits")
    assert suit_entries is not None and len(suit_entries) >= 1
    top = suit_entries[0]
    assert top.is_dir is False
    assert top.name.endswith("DSC_002.png")

    # 3. Reading bytes through the virtual path returns the exact real file bytes on disk
    vpath = f"\\Suits\\{top.name}"
    raw_virtual = resolver.read_file_bytes(vpath, 0, 256)
    raw_disk = sample_images_dir["suit"].read_bytes()[:256]
    assert raw_virtual == raw_disk

    # 4. Ad-hoc `\_search\green forest` works dynamically without being saved
    adhoc_entries = resolver.list_dir("\\_search\\green forest")
    assert adhoc_entries is not None and len(adhoc_entries) >= 1
    assert adhoc_entries[0].name.endswith("DSC_003.png")

    # Non-existent virtual path returns None
    assert resolver.resolve_entry("\\DoesNotExist") is None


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
