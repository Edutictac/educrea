"""Connect to the address that was checked, not to whatever the name resolves to a moment later (DNS rebinding).

Host and SNI keep the name, so virtual hosts and the TLS certificate work as usual.
"""
import httpx


def pinned(url: str, address: str) -> dict:
    """Arguments for httpx.stream/request that reach `url` through an already validated address."""
    target = httpx.URL(url)
    return {"url": target.copy_with(host=address), "headers": {"Host": target.netloc.decode("ascii")},
            "extensions": {"sni_hostname": target.raw_host.decode("ascii")}, "follow_redirects": False}
