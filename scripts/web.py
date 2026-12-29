"""Fetching pages from the open web, with limits.

Links come from feeds that other people write, and this runs on a server with private
services next to it. So only http(s) to public addresses is allowed, redirects are checked
one by one, and downloads have a size cap.
"""
import ipaddress
import os
import socket
from urllib.parse import urljoin, urlparse

import requests

# Says honestly who is asking, so a site can allow, limit or refuse this program.
USER_AGENT = "Dawnsheet (personal newspaper; +https://github.com/byRaviM/Dawnsheet)"
MAX_BYTES = 15_000_000


class FetchError(Exception):
    pass


def check_public(url: str) -> None:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise FetchError("not a web address")
    if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
        # Behind a proxy, names resolve there. Literal addresses can still be checked.
        try:
            addresses = [ipaddress.ip_address(p.hostname)]
        except ValueError:
            if p.hostname == "localhost" or "." not in p.hostname:
                raise FetchError("not a public address")
            return
    else:
        try:
            found = socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)
        except OSError as e:
            raise FetchError(f"cannot resolve {p.hostname}") from e
        addresses = [ipaddress.ip_address(f[4][0].split("%")[0]) for f in found]
    if not all(a.is_global for a in addresses):
        raise FetchError("not a public address")


def fetch(url: str, timeout: int = 30) -> bytes:
    for _ in range(6):
        check_public(url)
        try:
            with requests.get(url, timeout=timeout, stream=True, allow_redirects=False, headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code != 200:
                    raise FetchError(f"HTTP {r.status_code}")
                body = b""
                for chunk in r.iter_content(65536):
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise FetchError("too large")
                return body
        except requests.RequestException as e:
            raise FetchError(type(e).__name__) from e
    raise FetchError("too many redirects")
