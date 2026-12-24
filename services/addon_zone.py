from __future__ import annotations

import threading
from contextlib import contextmanager

from services import addon_api as _api

_local = threading.local()


def current() -> str:
    return getattr(_local, "zone", _api.ZONE_OTHER)


@contextmanager
def zone(name: str):
    prev = getattr(_local, "zone", None)
    _local.zone = name
    try:
        yield
    finally:
        if prev is None:
            try:
                del _local.zone
            except AttributeError:
                pass
        else:
            _local.zone = prev


def run_in(name: str, fn, *args, **kwargs):
    with zone(name):
        return fn(*args, **kwargs)
