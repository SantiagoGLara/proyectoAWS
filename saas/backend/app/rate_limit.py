"""Limitador de tasa en memoria por dirección IP (ventana deslizante de 60 s)."""

import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Controla la cantidad de solicitudes por minuto para proteger la disponibilidad de la API."""

    def __init__(self, limit_per_minute: int = 60, window_seconds: int = 60) -> None:
        self.limit = max(1, limit_per_minute)
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        """Verifica si la clave puede realizar una solicitud. Retorna (permitido, retry_after_seg)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.limit:
                retry_after = max(1, int(bucket[0] + self.window_seconds - now) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0
