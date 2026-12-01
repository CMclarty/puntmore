"""A cache that actually forgets things.

Every cache in this app used to be a plain dict with a timestamp beside each
value. The timestamp decided whether a value could be REUSED — it never removed
the entry, so nothing was ever freed. A dict keyed by fixture id, fed by a loop
that runs every ten minutes forever, is not a cache; it is a list of every
fixture the app has ever seen, held in memory until the process dies. On a
512 MB box that ends one way, and it did: Render killed the instance.

Two bounds, because either alone leaks:

  TTL      an entry past its time is dropped, not merely ignored. Expired
           entries are swept on write, so a key that is never asked for again
           still goes away — which is the normal case here, since fixtures stop
           being queried the moment they kick off.

  MAXSIZE  a hard ceiling on entries, oldest evicted first. The TTL alone
           cannot bound a burst: a big enough sheet can insert faster than
           anything expires, and the ceiling is what makes the worst case a
           number you can multiply by the entry size and reason about.

Deliberately not `functools.lru_cache`: these hold values fetched over the
network with a freshness requirement, and lru_cache has no notion of time.
"""
from collections import OrderedDict
import threading
import time

# Returned by `get` on a miss, so a cached None (a fixture we know has no grid)
# is distinguishable from nothing cached. That distinction is load-bearing —
# without it every unfittable fixture is re-fetched and re-fitted every pass.
MISS = object()


class TTLCache:
    """Bounded, expiring key/value store, safe between threads.

    Callers are the scheduler's threads and request handlers. Every mutation
    and every walk of the entries holds one lock, and a reader gets a copy:
    an ingest storing thousands of entries while the sweep read `values()`
    raised "OrderedDict mutated during iteration" (1 Dec 2026), which costs a
    sweep or a page. Each call holds the lock only for its own dict work, never
    across a fetch, so a miss still costs no more than it did.
    """

    def __init__(self, ttl: float, maxsize: int):
        self._ttl = ttl
        self._maxsize = maxsize
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.RLock()
        self.writes = 0          # every `set`, so a saver can tell it changed
        self.evicted = 0         # live entries pushed out by the size ceiling

    def __len__(self) -> int:
        return len(self._data)

    def get(self, key, ttl: float | None = None):
        """The live value for `key`, or MISS. `ttl` overrides this cache's own.

        An expired entry is deleted here as well as on write — a cache that is
        read but not written (every fetch failing, say) would otherwise hold its
        last contents for ever.
        """
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return MISS
            stored_at, value = entry
            if time.monotonic() - stored_at >= (self._ttl if ttl is None else ttl):
                del self._data[key]
                return MISS
            self._data.move_to_end(key)
            return value

    def set(self, key, value) -> None:
        with self._lock:
            self._put(key, value, time.monotonic())
            self._sweep()

    def set_many(self, items) -> None:
        """`set` for each (key, value), sweeping once for the batch: a sweep
        walks every entry, so one per write made storing 20,000 take ~8 s."""
        with self._lock:
            now = time.monotonic()
            for key, value in items:
                self._put(key, value, now)
            self._sweep()

    def _put(self, key, value, now: float) -> None:
        self.writes += 1
        self._data[key] = (now, value)
        self._data.move_to_end(key)

    def _sweep(self) -> None:
        """Under the lock."""
        now = time.monotonic()
        # Expired first: it frees the entries nobody wants before falling back
        # to evicting ones that are still live.
        for k in [k for k, (at, _) in self._data.items() if now - at >= self._ttl]:
            del self._data[k]
        while len(self._data) > self._maxsize:
            self._data.popitem(last=False)   # oldest touched
            self.evicted += 1

    def peek(self, key):
        """The value for `key` if not expired by the cache's OWN ttl, without
        refreshing its position — for deciding which per-read ttl applies."""
        with self._lock:
            entry = self._data.get(key)
        if entry is None or time.monotonic() - entry[0] >= self._ttl:
            return MISS
        return entry[1]

    def values(self) -> list:
        """Every live value, oldest touched first, as a copy. Sweeps as it
        goes, so a cache that is only ever read in bulk still sheds its
        expired entries."""
        with self._lock:
            self._sweep()
            return [v for _, v in self._data.values()]

    def dump(self) -> list:
        """[(key, age in seconds, value)] for every live entry, oldest touched
        first: what `load` reads back (cards/fit_store.py)."""
        now = time.monotonic()
        with self._lock:
            items = list(self._data.items())
        return [(k, now - at, v) for k, (at, v) in items if now - at < self._ttl]

    def load(self, items) -> int:
        """Put `dump`'s entries back at the age they had. One already past the
        TTL is skipped, and a key already held is left alone. Returns the
        entries added."""
        now = time.monotonic()
        added = 0
        with self._lock:
            for key, age, value in items:
                if age >= self._ttl or key in self._data:
                    continue
                self._data[key] = (now - age, value)
                added += 1
            self._sweep()
        return added

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
