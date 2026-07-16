from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable

from .models import Investigation


class InvestigationStore:
    """Bounded process-local storage for the read-only portfolio workflow."""

    def __init__(
        self,
        *,
        max_items: int = 250,
        ttl_seconds: float = 3600,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_items = max_items
        self.ttl_seconds = ttl_seconds
        self.clock = clock
        self._items: OrderedDict[str, tuple[float, Investigation]] = OrderedDict()
        self._lock = threading.RLock()

    def _evict(self) -> None:
        cutoff = self.clock() - self.ttl_seconds
        while self._items:
            _, (created_at, _) = next(iter(self._items.items()))
            if created_at > cutoff:
                break
            self._items.popitem(last=False)
        while len(self._items) > self.max_items:
            self._items.popitem(last=False)

    def put(self, investigation: Investigation) -> None:
        with self._lock:
            self._evict()
            self._items[investigation.investigation_id] = (self.clock(), investigation)
            self._items.move_to_end(investigation.investigation_id)
            self._evict()

    def get(self, investigation_id: str) -> Investigation:
        with self._lock:
            self._evict()
            try:
                _, investigation = self._items[investigation_id]
            except KeyError as exc:
                raise KeyError(investigation_id) from exc
            self._items.move_to_end(investigation_id)
            return investigation

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
