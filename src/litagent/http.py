from __future__ import annotations
import os
import time
import requests

DEFAULT_UA = os.getenv(
    "LITAGENT_USER_AGENT",
    "LiteratureEvidenceAgent/0.1 (research prototype)"
)

class HTTPClient:
    def __init__(self, timeout: int = 30, min_interval: float = 0.12):
        self.timeout = timeout
        self.min_interval = min_interval
        self._last = 0.0
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": DEFAULT_UA})

    def get(self, url: str, **kwargs):
        dt = time.time() - self._last
        if dt < self.min_interval:
            time.sleep(self.min_interval - dt)
        r = self.session.get(url, timeout=self.timeout, **kwargs)
        self._last = time.time()
        r.raise_for_status()
        return r
