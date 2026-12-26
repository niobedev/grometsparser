"""Shared HTTP helper: every request gets a timeout and a few retries."""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

TIMEOUT = 30

_session = requests.Session()
_session.mount(
    "https://",
    HTTPAdapter(
        max_retries=Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            raise_on_status=False,
        )
    ),
)


def get(url, **kwargs):
    kwargs.setdefault("timeout", TIMEOUT)
    return _session.get(url, **kwargs)
