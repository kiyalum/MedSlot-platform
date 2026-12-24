from django.core.cache import cache

SLOTS_VER_KEY = "slots:ver:{procedure_id}:{date_str}"
SLOTS_DATA_KEY = "slots:v{ver}:{procedure_id}:{date_str}:{lang}"


def get_slots_version(procedure_id: int, date_str: str) -> int:
    key = SLOTS_VER_KEY.format(procedure_id=procedure_id, date_str=date_str)
    ver = cache.get(key)
    if ver is None:
        ver = 1
        cache.set(key, ver, timeout=None)
    return ver


def bump_slots_version(procedure_id: int, date_str: str) -> None:
    key = SLOTS_VER_KEY.format(procedure_id=procedure_id, date_str=date_str)
    current = cache.get(key)
    if current is None:
        cache.set(key, 2, timeout=None)
        return
    try:
        new_ver = cache.incr(key)
    except (ValueError, TypeError):
        new_ver = None

    if new_ver is None or int(new_ver) <= int(current):
        cache.set(key, int(current) + 1, timeout=None)


def get_cached_slots(procedure_id: int, date_str: str, lang: str, loader_fn):
    ver = get_slots_version(procedure_id, date_str)
    key = SLOTS_DATA_KEY.format(
        ver=ver, procedure_id=procedure_id, date_str=date_str, lang=lang
    )
    data = cache.get(key)
    if data is None:
        data = loader_fn()
        cache.set(key, data, timeout=300)
    return data
