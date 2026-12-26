"""Hostile or oversized reference documents must not take the memory, the connections or the time of everybody else."""
import io
import shutil
import socket
import ssl
import subprocess
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from fastapi import HTTPException
from sqlalchemy.orm import Session

from conftest import engine
from educrea_api.db import get_db
from educrea_api.main import app
from educrea_api.services import converter, fetch_url, image_banks, inspire, render
from educrea_api.services import sources as service
from test_sources import project

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40

TOOLS = pytest.mark.skipif(not all(map(shutil.which, ("pandoc", "pdftoppm", "tesseract", "bwrap", "prlimit"))),
                           reason="conversion tools not installed")
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
OFFICE = "http://schemas.openxmlformats.org"


def packed_docx(paragraphs: int) -> bytes:
    """A few kilobytes that unpack into a very long document."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", f'<Types xmlns="{OFFICE}/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                         'wordprocessingml.document.main+xml"/></Types>')
        archive.writestr("_rels/.rels", f'<Relationships xmlns="{OFFICE}/package/2006/relationships"><Relationship Id="r1" '
                         f'Type="{OFFICE}/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{WORD}"><w:body>'
                         + "<w:p><w:r><w:t>Contenido</w:t></w:r></w:p>" * paragraphs + "</w:body></w:document>")
    return out.getvalue()


@TOOLS
def test_a_small_file_cannot_take_all_the_memory(monkeypatch):
    assert "Contenido" in service.extract("normal.docx", packed_docx(50))[0][1]
    # A smaller ceiling than the real one, so that the test does not need a gigabyte to prove that it is applied.
    monkeypatch.setattr(converter, "PANDOC_HEAP", ["+RTS", "-M60m", "-RTS"])
    with pytest.raises(HTTPException) as caught:
        service.extract("bomba.docx", packed_docx(200_000))
    assert caught.value.status_code == 422


@TOOLS
def test_exports_have_the_same_memory_limit(monkeypatch, tmp_path):
    many_links = "[a](https://example.org) " * 10_000  # took more than 2 GB
    assert converter.convert(many_links[:2500], "Normal", "docx").startswith(b"PK")
    monkeypatch.setattr(converter, "PANDOC_HEAP", ["+RTS", "-M60m", "-RTS"])
    with pytest.raises(HTTPException) as caught:
        converter.convert(many_links, "Enlaces", "docx")
    assert caught.value.status_code == 422
    # The browser that draws the PNG and PDF exports starts with its own limit (sh counts in kilobytes).
    shown = subprocess.run(render._browser(tmp_path, ["sh", "-c", "ulimit -d"]), capture_output=True, text=True, check=True)
    assert int(shown.stdout) == render.MAX_BROWSER_DATA // 1024


@TOOLS
def test_a_giant_page_is_not_drawn():
    page = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 14400 14400]>>endobj\ntrailer<</Root 1 0 R>>\n")
    with pytest.raises(HTTPException) as caught:
        service.extract("pagina.pdf", page)
    assert caught.value.status_code == 422


def test_conversions_wait_for_a_turn(monkeypatch):
    monkeypatch.setattr(service.shutil, "which", lambda name: name)
    monkeypatch.setattr(service, "SLOT_SECONDS", 0.05)
    monkeypatch.setattr(service, "_slots", threading.BoundedSemaphore(1))
    monkeypatch.setattr(service, "_converted_text", lambda ext, data: "Texto")
    assert service.extract("a.docx", b"x") == [(None, "Texto")]
    with service._slots, pytest.raises(HTTPException) as caught:
        service.extract("a.docx", b"x")
    assert caught.value.status_code == 429
    assert service.extract("a.docx", b"x") == [(None, "Texto")]  # the turn is given back


# --- Downloads ---

def slow_server(headers_end: bool) -> str:
    """A web server on this computer that never ends its answer: one byte now and then."""
    server = socket.create_server(("127.0.0.1", 0))

    def answer():
        connection, _ = server.accept()
        with connection:
            connection.recv(4096)
            connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n" + (b"\r\n" if headers_end else b"X-Slow: "))
            try:
                while True:
                    connection.sendall(b"a")
                    time.sleep(0.05)
            except OSError:
                pass
    threading.Thread(target=answer, daemon=True).start()
    return f"http://127.0.0.1:{server.getsockname()[1]}/a.txt"


@pytest.mark.parametrize("headers_end", (True, False))
def test_a_download_that_never_ends_is_cut(monkeypatch, headers_end):
    monkeypatch.setattr(fetch_url, "validate", lambda url: (url, "127.0.0.1"))
    monkeypatch.setattr(fetch_url, "TOTAL_SECONDS", 0.5)
    started = time.monotonic()
    with pytest.raises(HTTPException) as caught:
        fetch_url.fetch(slow_server(headers_end))
    assert caught.value.status_code == 504 and time.monotonic() - started < 5


def certificate(folder) -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(timezone.utc)
    signed = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
              .serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
              .sign(key, hashes.SHA256()))
    path = folder / "server.pem"
    path.write_bytes(signed.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return str(path)


def test_cutting_a_secure_download_does_not_touch_other_connections(monkeypatch, tmp_path):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate(tmp_path))
    server = socket.create_server(("127.0.0.1", 0))
    others_ready = threading.Event()

    def answer():
        connection, _ = server.accept()
        try:
            with context.wrap_socket(connection, server_side=True) as secure:
                secure.recv(4096)
                secure.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\nHola")
                others_ready.wait(5)
                secure.sendall(b"a")  # wakes up whoever is still reading
        except OSError:
            pass
    threading.Thread(target=answer, daemon=True).start()
    monkeypatch.setattr(fetch_url, "client", lambda: httpx.Client(timeout=5, verify=False))
    monkeypatch.setattr(fetch_url, "validate", lambda url: (url, "127.0.0.1"))
    monkeypatch.setattr(fetch_url, "TOTAL_SECONDS", 0.5)
    caught = []

    def download():
        try:
            fetch_url.fetch(f"https://localhost:{server.getsockname()[1]}/a.txt")
        except HTTPException as exc:
            caught.append(exc.status_code)
    reader = threading.Thread(target=download)
    reader.start()
    time.sleep(1)  # the time is over: these connections of other people get the descriptors that are free now
    others = [end for _ in range(20) for end in socket.socketpair()]
    try:
        for end in others:
            end.sendall(b"x" * 100)
        others_ready.set()
        reader.join(10)
        for end in others:
            end.setblocking(False)
        assert caught == [504]
        assert [len(end.recv(1000)) for end in others] == [100] * len(others)
    finally:
        for end in others:
            end.close()


def test_only_a_few_downloads_at_once(monkeypatch):
    monkeypatch.setattr(fetch_url, "_slots", threading.BoundedSemaphore(1))
    monkeypatch.setattr(fetch_url, "_fetch", lambda url: (url, ".txt", b"Texto"))
    with fetch_url._slots, pytest.raises(HTTPException) as caught:
        fetch_url.fetch("https://example.org/a")
    assert caught.value.status_code == 429
    assert fetch_url.fetch("https://example.org/a")[2] == b"Texto"


def test_refreshing_a_source_has_the_same_limit_as_adding_it(client, monkeypatch):
    texts = iter([b"Contenido de partida con texto suficiente.", b"a " * (service.MAX_TEXT_CHARS // 2 + 1)])
    monkeypatch.setattr(fetch_url, "fetch", lambda url: ("https://example.org/a.txt", ".txt", next(texts)))
    headers, base, _ = project(client)
    source = client.post(f"{base}/sources/url", headers=headers, json={"url": "https://example.org/a.txt"}).json()
    assert client.post(f"{base}/sources/{source['id']}/refresh", headers=headers).status_code == 413
    assert client.get(f"{base}/sources").json()[0]["chars"] == source["chars"]


def test_no_database_connection_is_held_while_another_server_answers(client, monkeypatch):
    sessions = []

    def watched():
        with Session(engine) as session:
            sessions.append(session)
            yield session
    headers, base, _ = project(client)
    app.dependency_overrides[get_db] = watched
    asked = []

    def outside(result):
        def answer(*_args, **_kwargs):
            asked.append(sessions[-1].in_transaction())
            return result
        return answer
    monkeypatch.setattr(fetch_url, "fetch", outside(("https://example.org/a.txt", ".txt", b"Contenido con texto suficiente.")))
    monkeypatch.setattr(image_banks, "search", outside({"items": []}))
    monkeypatch.setattr(image_banks, "image", outside((PNG, "image/png")))
    monkeypatch.setattr(image_banks, "import_asset", outside((PNG, "a", "Autoría")))
    monkeypatch.setattr(inspire, "catalogue", outside([]))
    monkeypatch.setattr(inspire, "base_url", lambda: "https://example.org")
    monkeypatch.setattr(inspire, "thumbnail", outside((PNG, "image/png")))
    monkeypatch.setattr(inspire, "version", outside(("Título", "Origen", {"ficha.md": "# Título\n"}, [])))
    source = client.post(f"{base}/sources/url", headers=headers, json={"url": "https://example.org/a.txt"})
    responses = [source, client.post(f"{base}/sources/{source.json()['id']}/refresh", headers=headers),
                 client.get("/api/image-banks/arasaac/search", params={"q": "sol"}),
                 client.get("/api/image-banks/arasaac/1/thumbnail"), client.get("/api/image-banks/arasaac/1/content"),
                 client.post(f"{base}/assets/from-bank", headers=headers, json={"provider": "arasaac", "id": 1, "alt": "Sol"}),
                 client.get("/api/inspire"), client.get("/api/inspire/a/thumbnail"),
                 client.post("/api/inspire/a/version", headers=headers)]
    assert [response.status_code for response in responses] == [201, 200, 200, 200, 200, 201, 200, 200, 201]
    assert len(asked) == len(responses) and not any(asked)
