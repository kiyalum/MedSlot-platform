from django.core.cache.backends.locmem import LocMemCache

from apps.catalog.cache import bump_slots_version, get_cached_slots, get_slots_version


def test_slots_version_and_cache_invalidation(monkeypatch):
    mem_cache = LocMemCache("test-slots", {})
    monkeypatch.setattr("apps.catalog.cache.cache", mem_cache)

    assert get_slots_version(1, "2026-12-25") == 1

    calls = 0

    def loader():
        nonlocal calls
        calls += 1
        return ["10:00"]

    first = get_cached_slots(1, "2026-12-25", "uk", loader)
    second = get_cached_slots(1, "2026-12-25", "uk", loader)
    assert first == ["10:00"]
    assert second == ["10:00"]
    assert calls == 1

    bump_slots_version(1, "2026-12-25")
    assert get_slots_version(1, "2026-12-25") == 2

    third = get_cached_slots(1, "2026-12-25", "uk", loader)
    assert third == ["10:00"]
    assert calls == 2


def test_bump_slots_version_fallback_when_incr_fails(monkeypatch):
    mem_cache = LocMemCache("test-slots-fallback", {})
    monkeypatch.setattr("apps.catalog.cache.cache", mem_cache)

    def raise_value_error(_key):
        raise ValueError("missing")

    monkeypatch.setattr(mem_cache, "incr", raise_value_error)

    bump_slots_version(5, "2026-12-26")
    assert mem_cache.get("slots:ver:5:2026-12-26") == 2
