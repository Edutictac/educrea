"""Hostile or oversized reference documents must not take the memory, the connections or the time of everybody else."""
import io
import shutil
import threading
import zipfile

import pytest
from fastapi import HTTPException

from educrea_api.services import sources as service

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
    monkeypatch.setattr(service, "PANDOC_HEAP", ["+RTS", "-M60m", "-RTS"])
    with pytest.raises(HTTPException) as caught:
        service.extract("bomba.docx", packed_docx(200_000))
    assert caught.value.status_code == 422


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
