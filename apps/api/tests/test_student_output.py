"""What the pupil receives: SCORM results, keyboard, screen reader and paper, on the real engines."""
import json
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from educrea_api.services import render, scorm, templates as service, to_ficha, worksheet
from test_ai import setup_user
from test_templates import BROWSER, inline, run_in_browser

browser = pytest.mark.skipif(not (BROWSER and shutil.which("bwrap")), reason="chromium/bwrap not installed")
paper = pytest.mark.skipif(not (BROWSER and shutil.which("bwrap") and shutil.which("pdftotext")), reason="chromium/bwrap/pdftotext not installed")


def activity(template_id: str, data: dict | None = None, **brief) -> dict[str, str]:
    files = service.initial_files(template_id, {"title": "Prova", "language": "va", **brief})
    files["datos.js"] = service.data_js({**service.parse_data(files["datos.js"]), **(data or {})})
    assert service.validate_data(template_id, files["datos.js"]) == []
    return files


def run(files: dict[str, str], script: str, head: str = "") -> dict:
    """Runs the script after the engine; it leaves its findings in `out`."""
    page = inline(files).replace("<head>", "<head>" + head, 1)
    script = f"<script>var out = {{}};{script};document.body.setAttribute('data-out', encodeURIComponent(JSON.stringify(out)))</script></body>"
    dom = run_in_browser(page.replace("</body>", script))
    from urllib.parse import unquote
    return json.loads(unquote(re.search(r'data-out="([^"]*)"', dom).group(1)))


def printed(files: dict[str, str]) -> str:
    pdf = render.render_pdf(inline(files))
    return subprocess.run(["pdftotext", "-layout", "-", "-"], input=pdf, capture_output=True, check=True).stdout.decode()


LMS = """<script>window.store = %s; window.API = {
  LMSInitialize: function () { return 'true' }, LMSGetValue: function (k) { return store[k] || '' },
  LMSSetValue: function (k, v) { store[k] = v; return 'true' }, LMSCommit: function () { return 'true' },
  LMSFinish: function () { return 'true' } }</script><script>%s</script>"""


@browser
@pytest.mark.parametrize("saved,expected", [("80", "80"), ("0", "50"), ("", "50")])
def test_coming_back_to_a_scorm_activity_never_lowers_the_score(saved, expected):
    head = LMS % (json.dumps({"cmi.core.score.raw": saved, "cmi.core.lesson_status": "completed" if saved else ""}), scorm.SCORM_JS.read_text())
    files = activity("verdadero_falso")
    out = run(files, "document.querySelector('input[name=vf0][value=\"true\"]').checked = true;"
                     "document.querySelector('.principal').click(); out.score = store['cmi.core.score.raw']; out.status = store['cmi.core.lesson_status']", head)
    assert out == {"score": expected, "status": "completed"}


@pytest.mark.parametrize("template_id", ["tarjetas", "lectura"])
def test_scorm_leaves_completion_to_the_engines_that_report_it(client: TestClient, template_id):
    import io
    import zipfile

    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    client.post(f"{base}/template", headers=headers, json={"template": template_id, "brief": {"title": "Prova"}})

    def index() -> str:
        return zipfile.ZipFile(io.BytesIO(client.get(f"{base}/export.scorm.zip").content)).read("index.html").decode()

    assert 'src="scorm.js"' in index() and "EduScorm.complete" not in index()
    # An engine from before that report existed would never be completed: it still is, on opening.
    script = next(f for f in client.get(f"{base}/files").json() if f["path"] == "script.js")
    client.put(f"{base}/files/{script['id']}", headers=headers, json={"content": "// motor antic", "expected_version": script["version"]}).raise_for_status()
    assert "EduScorm.complete" in index()


@browser
def test_enter_in_a_battery_gap_does_not_reload_the_page():
    gap = {"type": "gap", "mode": "text", "items": [{"text": "Bec ___.", "answers": ["aigua"]}]}
    out = run(activity("bateria", {"blocks": [gap]}),
              "out.sent = document.querySelector('form').dispatchEvent(new Event('submit', { cancelable: true }))")
    assert out == {"sent": False}


@browser
def test_repeated_steps_are_right_in_either_place():
    steps = {"items": [{"text": t} for t in ("a", "x", "b", "x")]}
    out = run(activity("ordenar", steps), """
      EDU.report = function (right, total) { out.score = right + '/' + total };
      function rows() { return Array.from(document.querySelectorAll('.lista li')) }
      function name(li) { return li.querySelector('strong').textContent.replace(/^\\d+\\. /, '') }
      ;['a', 'x', 'b', 'x'].forEach(function (wanted, place) {
        var at = rows().findIndex(function (li, i) { return i >= place && name(li) === wanted });
        for (; at > place; at--) rows()[at].querySelector('button').click() });
      document.querySelector('.principal').click(); out.first = out.score;
      // Swap both «x»: the pupil sees the same list, whichever came first in the shuffle.
      function up(i) { rows()[i].querySelector('button').click() }
      up(3); up(2); up(3); document.querySelector('.principal').click(); out.list = rows().map(name).join('')""")
    assert out == {"score": "4/4", "first": "4/4", "list": "axbx"}


@browser
@pytest.mark.parametrize("steps", ["ab", "axx", "xax"])
@pytest.mark.parametrize("draw", ["0", "0.999", "0.5"])
def test_ordering_never_starts_solved(steps, draw):
    out = run(activity("ordenar", {"items": [{"text": t} for t in steps]}),
              "out.list = Array.from(document.querySelectorAll('.lista strong')).map(function (s) { return s.textContent.replace(/^\\d+\\. /, '') }).join('')",
              f"<script>Math.random = function () {{ return {draw} }}</script>")
    assert out["list"] != steps and sorted(out["list"]) == sorted(steps)


@browser
@pytest.mark.parametrize("template_id,data", [
    ("huecos", {"mode": "text", "items": [{"text": "Bec ___.", "answers": ["l'aigua"]}]}),
    ("bateria", {"blocks": [{"type": "gap", "mode": "text", "items": [{"text": "Bec ___.", "answers": ["l'aigua"]}]}]})])
def test_the_apostrophe_of_a_phone_keyboard_is_accepted(template_id, data):
    out = run(activity(template_id, data), """
      var field = document.querySelector('.respuesta-hueco'), check = document.querySelector('.principal');
      out.marks = ['l\\u2019aigua', "l'aigua", 'laigua'].map(function (v) { field.value = v; check.click(); return document.querySelector('.resultado').textContent })""")
    assert out["marks"] == ["1 de 1", "1 de 1", "0 de 1"]


@browser
@pytest.mark.parametrize("template_id", ["emparejar", "clasificar"])
def test_an_empty_answer_is_not_called_wrong(template_id):
    out = run(activity(template_id), "document.querySelector('.principal').click(); out.mark = document.querySelector('.lista .mal').textContent")
    assert out == {"mark": "Sense respondre."}


@browser
@pytest.mark.parametrize("template_id", ["bateria", "clasificar", "crucigrama", "cuestionario", "emparejar", "escucha", "huecos", "verdadero_falso"])
def test_the_score_is_announced_once_and_each_result_belongs_to_its_question(template_id):
    out = run(activity(template_id), """
      document.querySelector('.principal').click();
      var score = document.querySelector('.resultado').textContent;
      out.regions = Array.from(document.querySelectorAll('[aria-live]')).filter(function (r) { return r.textContent === score }).map(function (r) { return r.id });
      out.loose = Array.from(document.querySelectorAll('#app .mal')).filter(function (m) { return !m.id || !document.querySelector('[aria-describedby="' + m.id + '"]') }).length""")
    assert out == {"regions": ["estado"], "loose": 0}


@paper
def test_a_reading_is_printed_whole_and_the_screen_stays_as_it_was():
    files = activity("lectura", {"sections": [{"heading": "U", "text": "PRIMERA", "more": "AMPLIADA"}, {"heading": "Dos", "text": "SEGONA"}]})
    text = printed(files)
    assert "PRIMERA" in text and "AMPLIADA" in text and "SEGONA" in text
    out = run(files, """window.dispatchEvent(new Event('beforeprint')); window.dispatchEvent(new Event('afterprint'));
      out.sections = document.querySelectorAll('section').length; out.open = document.querySelectorAll('details[open]').length;
      document.querySelector('.principal').click(); out.next = document.querySelectorAll('section').length""")
    assert out == {"sections": 1, "open": 0, "next": 2}


@paper
def test_paper_shows_the_back_of_the_cards_and_the_answers_to_match():
    text = printed(activity("tarjetas"))
    assert "Lluna" in text and "Satèl·lit de la Terra" in text and "Prem per a girar" not in text
    assert "Miola" in printed(activity("emparejar")) and "Miola" in printed(activity("emparejar", level="infantil"))


@browser
@pytest.mark.parametrize("template_id", ["sopa_letras", "crucigrama"])
def test_large_boards_fit_the_paper(template_id):
    words = {"words": [{"word": w, "clue": "Pista"} for w in ("Programadores", "Constel·lació", "Extraordinari", "Satèl·lit", "Estrela", "Òrbita")]}
    files = activity(template_id, words, accessibility={"large_text": True, "high_contrast": True})
    files["style.css"] = files["style.css"].replace("@media print", "@media all")  # the paper styles, measured on screen
    out = run(files, "document.body.style.width = '180mm'; var box = document.querySelector('.tablero-scroll');"
                     "out.fits = document.querySelector('.tablero-scroll table').getBoundingClientRect().right <= box.getBoundingClientRect().right + 1")
    assert out == {"fits": True}


@paper
def test_a_board_is_not_split_between_pages():
    words = {"words": [{"word": w, "clue": "Pista"} for w in ("Programadores", "Constel·lació", "Satèl·lit", "Estrela", "Terra", "Lluna",
                                                                "Sol", "Plançó", "Cometa", "Galàxia", "Òrbita", "Planeta")]}
    pages = printed(activity("crucigrama", words, accessibility={"large_text": True, "high_contrast": True})).split("\f")
    # Numbers alone are those of the board: every one is on the same page.
    assert len([page for page in pages if re.search(r"^[\s\d]*\d[\s\d]*$", page, re.M)]) == 1


def test_a_reading_worksheet_keeps_each_part_out_of_the_previous_question():
    question = {"text": "Què?", "options": ["Sí", "No"], "answer": 0}
    data = service.parse_data(activity("lectura")["datos.js"])
    data["sections"] = [{"heading": "U", "text": "Primera.", "question": question},
                        {"heading": "Dos", "text": "Segona.", "image": "imagenes/sol.png", "alt": "El Sol", "question": question}]
    sheet = to_ficha.ficha_from_data("lectura", service.data_js(data))
    assert "![El Sol](imagenes/sol.png)" in sheet and service.count_exercises(sheet) == 2
    body = worksheet.worksheet_body("ficha.md", sheet, "ca-ES-valencia")
    first_box = body[body.index("Què?"):body.index("</ol>")]
    assert "Segona." not in first_box and "Segona." in body
