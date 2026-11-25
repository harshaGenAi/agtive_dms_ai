import hashlib
import re

import pytest

from app.files import FileNotFound, FileStore, FileStoreFull


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make(ttl=100, max_per_user=5):
    clock = FakeClock()
    return FileStore(ttl=ttl, max_per_user=max_per_user, clock=clock), clock


def test_put_then_get_returns_same_bytes_and_sha():
    store, _ = make()
    f = store.put("u1", "a.xlsx", b"hello")
    got = store.get("u1", f.file_id)
    assert got.content == b"hello"
    assert got.sha256 == hashlib.sha256(b"hello").hexdigest()
    assert got.owner == "u1" and got.name == "a.xlsx" and got.kind == "upload"


def test_get_other_owner_raises_file_not_found():
    store, _ = make()
    f = store.put("u1", "a.xlsx", b"x")
    with pytest.raises(FileNotFound):
        store.get("u2", f.file_id)


def test_expired_file_is_gone_after_ttl():
    store, clock = make(ttl=100)
    f = store.put("u1", "a.xlsx", b"x")
    clock.now += 101
    with pytest.raises(FileNotFound):
        store.get("u1", f.file_id)


def test_sixth_file_raises_file_store_full_but_expired_ones_do_not_count():
    store, clock = make(ttl=100, max_per_user=5)
    for i in range(5):
        store.put("u1", f"{i}.xlsx", bytes([i]))
    with pytest.raises(FileStoreFull):
        store.put("u1", "6.xlsx", b"6")
    # another owner is unaffected
    store.put("u2", "o.xlsx", b"o")
    clock.now += 101
    store.put("u1", "6.xlsx", b"6")


def test_find_consumed_duplicate_matches_only_consumed_files_with_same_hash_of_same_owner():
    store, _ = make()
    f = store.put("u1", "a.xlsx", b"same")
    sha = f.sha256
    assert store.find_consumed_duplicate("u1", sha) is None
    f.consumed = True
    assert store.find_consumed_duplicate("u1", sha) is f
    assert store.find_consumed_duplicate("u2", sha) is None
    assert store.find_consumed_duplicate("u1", "0" * 64) is None


def test_file_ids_are_unguessable():
    store, _ = make()
    f = store.put("u1", "a.xlsx", b"x")
    assert len(f.file_id) >= 32
    assert re.fullmatch(r"[0-9a-f]+", f.file_id)


def test_delete_removes_file_and_is_idempotent():
    store, _ = make()
    f = store.put("u1", "a.xlsx", b"x")
    store.delete("u2", f.file_id)  # wrong owner: no-op
    assert store.get("u1", f.file_id) is f
    store.delete("u1", f.file_id)
    store.delete("u1", f.file_id)
    with pytest.raises(FileNotFound):
        store.get("u1", f.file_id)
