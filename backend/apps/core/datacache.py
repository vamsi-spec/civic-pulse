"""
Cached answers that are never stale (production phase P6).

Every change to a complaint bumps one "data version" number in the shared cache. Cached dashboard numbers are
stored under the version they were computed for, so the first request after a change computes fresh numbers and
the rest are served from Redis. Bulk updates that bypass Django's save signals call bump() themselves.
"""

import hashlib
from contextlib import contextmanager
from functools import wraps

from django.core.cache import cache
from rest_framework.response import Response

VERSION_KEY = "civicpulse:data-version"
_paused = {"on": False}


def data_version():
    v = cache.get(VERSION_KEY)
    if v is None:
        cache.add(VERSION_KEY, 1, None)
        v = cache.get(VERSION_KEY) or 1
    return v


def bump(*args, **kwargs):
    """Mark all cached numbers as out of date (also usable as a signal receiver)."""
    if _paused["on"]:
        return
    try:
        cache.incr(VERSION_KEY)
    except ValueError:  # not set yet (or evicted)
        cache.set(VERSION_KEY, 2, None)


@contextmanager
def bulk_changes():
    """For bulk jobs (imports, load tests): one bump at the end instead of one per row."""
    _paused["on"] = True
    try:
        yield
    finally:
        _paused["on"] = False
        bump()


def request_key(name, request):
    params = "&".join(f"{k}={v}" for k, v in sorted(request.query_params.lists()))
    digest = hashlib.sha1(params.encode(), usedforsecurity=False).hexdigest()[:16]
    return f"civicpulse:an:{name}:{data_version()}:{digest}"


def cached_get(name, seconds):
    """Wrap a DRF view's get(): same filters + same data version → same answer, straight from the cache."""
    def wrap(get):
        @wraps(get)
        def inner(self, request, *args, **kwargs):
            key = request_key(name, request)
            hit = cache.get(key)
            if hit is not None:
                return Response(hit)
            response = get(self, request, *args, **kwargs)
            if response.status_code == 200:
                cache.set(key, response.data, seconds)
            return response
        return inner
    return wrap
