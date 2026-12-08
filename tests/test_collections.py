"""Tests for saved semantic Collections repository."""

from __future__ import annotations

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
