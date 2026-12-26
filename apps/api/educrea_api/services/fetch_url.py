"""Fetch a public document by URL for ingestion as a reference source.

Protections against SSRF (the server must never be used to reach the internal network):
- https (and http only if EDUCREA_ALLOW_INSECURE_URLS=true), standard ports, no credentials in the URL;
- every host name is resolved and *every* address must be public (no loopback, private, link-local, reserved);
- the connection goes to the address that was checked, so a second DNS answer cannot change the target;
- redirects are followed manually (max 3) and each hop is validated again;
- content type must be HTML, plain text, Markdown or PDF; size and total time are capped, and only a few downloads run
  at once: a server that sends one byte now and then must not keep the others waiting.
"""

import ipaddress
import re
import socket
import threading
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

from ..config import get_settings
from .pinned_http import pinned

MAX_BYTES = 25 * 1024 * 1024
TIMEOUT = 20
TOTAL_SECONDS = 60
MAX_REDIRECTS = 3
ALLOWED_TYPES = {
    "text/html": ".html", "application/xhtml+xml": ".html", "text/plain": ".txt", "text/markdown": ".md",
    "application/pdf": ".pdf",
}
USER_AGENT = "EduCrea/0.1 (reference source ingestion)"
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


_slots = threading.BoundedSemaphore(4)


def too_slow() -> HTTPException:
    return HTTPException(504, "La URL ha tardado demasiado en responder")


def client() -> httpx.Client:  # replaced in tests
    return httpx.Client(timeout=TIMEOUT, follow_redirects=False, headers={"User-Agent": USER_AGENT})


@contextmanager
def ended_after(seconds: float):
    """The client's timeout counts from the last byte: this one ends the whole download, headers included.

    Yields the `trace` that tells which connections to end. They are shut down through a duplicate, never closed from
    this thread: a closed descriptor is given at once to another connection, and the TLS reader would use that one."""
    connections: list[socket.socket] = []
    ended = threading.Event()

    def trace(event: str, info: dict) -> None:
        if event == "connection.connect_tcp.complete":
            connections.append(info["return_value"].get_extra_info("socket").dup())
            if ended.is_set():
                end()

    def end() -> None:
        ended.set()
        for connection in list(connections):
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:  # the other server has already left
                pass

    timer = threading.Timer(seconds, end)
    timer.daemon = True
    timer.start()
    try:
        yield trace
    finally:
        timer.cancel()
        timer.join()
        for connection in connections:
            connection.close()


def resolve(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise HTTPException(422, "No se ha podido resolver el dominio de la URL") from exc
    return sorted({info[4][0] for info in infos})


def is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    # Only globally routable addresses: excludes loopback, private, link-local, CGNAT, documentation and reserved.
    return ip.is_global


def validate(url: str) -> tuple[str, str]:
    """Returns the URL and the public address to connect to."""
    parts = urlsplit(url.strip())
    schemes = ("https", "http") if get_settings().allow_insecure_urls else ("https",)
    if parts.scheme not in schemes:
        raise HTTPException(422, "La URL debe empezar por https://" if parts.scheme == "http"
                            else "Solo se admiten URL http(s)")
    if not parts.hostname or "@" in parts.netloc:
        raise HTTPException(422, "URL no válida")
    if parts.port not in (None, 80, 443):
        raise HTTPException(422, "La URL usa un puerto no permitido")
    addresses = resolve(parts.hostname)
    if not addresses or not all(is_public(address) for address in addresses):
        raise HTTPException(422, "Esa URL apunta a una dirección interna; no se puede descargar")
    # IPv4 first: containers often have no IPv6 route, and only one address is tried.
    return url.strip(), min(addresses, key=lambda address: ipaddress.ip_address(address).version)


def fetch(url: str) -> tuple[str, str, bytes]:
    """Returns (final URL, extension, bytes)."""
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, "Hay demasiadas descargas en curso. Inténtalo de nuevo en unos segundos")
    try:
        return _fetch(url)
    finally:
        _slots.release()


def _fetch(url: str) -> tuple[str, str, bytes]:
    current, address = validate(url)
    deadline = time.monotonic() + TOTAL_SECONDS
    with client() as http, ended_after(TOTAL_SECONDS) as trace:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                if time.monotonic() > deadline:
                    raise too_slow()
                request = pinned(current, address)
                request["extensions"]["trace"] = trace
                with http.stream("GET", **request) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise HTTPException(502, "La URL redirige a un destino no válido")
                        current, address = validate(str(httpx.URL(current).join(location)))
                        continue
                    if response.status_code == 404:
                        raise HTTPException(422, "La URL no existe (404)")
                    if response.status_code >= 400:
                        raise HTTPException(502, f"El servidor de la URL respondió {response.status_code}")
                    content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
                    if content_type not in ALLOWED_TYPES:
                        raise HTTPException(422, "La URL no es HTML, texto, Markdown ni PDF")
                    chunks, size = [], 0
                    for chunk in response.iter_bytes():
                        if time.monotonic() > deadline:
                            raise too_slow()
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise HTTPException(413, "El documento de la URL supera los 25 MB")
                        chunks.append(chunk)
                    if time.monotonic() > deadline:  # cut by us: what has arrived is not the whole document
                        raise too_slow()
                    return current, ALLOWED_TYPES[content_type], b"".join(chunks)
            except httpx.TimeoutException as exc:
                raise too_slow() from exc
            except httpx.RequestError as exc:
                if time.monotonic() > deadline:
                    raise too_slow() from exc
                raise HTTPException(502, "No se ha podido descargar la URL") from exc
    raise HTTPException(502, "Demasiadas redirecciones")


def filename(url: str, extension: str) -> str:
    name = urlsplit(url).path.rsplit("/", 1)[-1] or "documento"
    name = re.sub(r"[^A-Za-z0-9._-]", "-", name)[:120] or "documento"
    return name if "." in name else name + extension


def suggested_title(data: bytes, extension: str, fallback: str) -> str:
    if extension == ".html":
        match = TITLE.search(data.decode("utf-8", errors="replace"))
        if match:
            title = " ".join(match.group(1).split())
            if title:
                return title[:200]
    return fallback
