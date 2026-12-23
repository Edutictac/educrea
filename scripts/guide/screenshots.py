#!/usr/bin/env python3
"""Regenerates the screenshots of /guia (apps/web/public/guide-shots) in every language.

Needs a local EduCrea with an empty throwaway database and Python with playwright and Pillow:
    python3 scripts/guide/screenshots.py http://127.0.0.1:5173
It registers a test account and uses the sample worksheet below: no AI, no real accounts, no personal data.
"""
import io
import shutil
import sys
import uuid
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / "apps/web/public/guide-shots"
TEXT = {
    "es": ("El ciclo del agua", "Cinco actividades sobre el ciclo del agua para 4.º de Primaria. Frases cortas. Incluye evaporación, condensación y precipitación.",
           "Cambia la actividad 2 por una más fácil y añade un ejemplo resuelto.",
           ["Objetivo", "Recuerda", "Actividades", "Autoevaluación", "Solucionario"],
           ["Reconocer las fases del ciclo del agua.", "El sol calienta el agua y la convierte en vapor.", "Al enfriarse, el vapor forma las nubes."],
           ["¿Qué hace el sol con el agua del mar?", "La evapora", "La congela", "La colorea"], ["Completa la frase.", "Cuando el vapor se enfría, forma las ____."],
           "Sé explicar cómo se forman las nubes.", "nubes"),
    "va": ("El cicle de l’aigua", "Cinc activitats sobre el cicle de l’aigua per a 4t de Primària. Frases curtes. Inclou evaporació, condensació i precipitació.",
           "Canvia l’activitat 2 per una més fàcil i afig un exemple resolt.",
           ["Objectiu", "Recorda", "Activitats", "Autoavaluació", "Solucionari"],
           ["Reconéixer les fases del cicle de l’aigua.", "El sol calfa l’aigua i la convertix en vapor.", "En refredar-se, el vapor forma els núvols."],
           ["Què fa el sol amb l’aigua de la mar?", "L’evapora", "La congela", "La pinta"], ["Completa la frase.", "Quan el vapor es refreda, forma els ____."],
           "Sé explicar com es formen els núvols.", "núvols"),
    "en": ("The water cycle", "Five activities about the water cycle for Year 4. Short sentences. Include evaporation, condensation and precipitation.",
           "Replace activity 2 with an easier one and add a worked example.",
           ["Objective", "Remember", "Activities", "Self-assessment", "Answer key"],
           ["Recognise the stages of the water cycle.", "The sun heats water and turns it into vapour.", "When vapour cools, it forms clouds."],
           ["What does the sun do to sea water?", "It evaporates it", "It freezes it", "It paints it"], ["Complete the sentence.", "When vapour cools, it forms ____."],
           "I can explain how clouds form.", "clouds"),
}


def worksheet(title, h, facts, quiz, gap, check, answer):
    options = "\n".join(f"   - [ ] {letter}) {text}" for letter, text in zip("abc", quiz[1:]))
    return (f"# {title}\n\n## {h[0]}\n\n{facts[0]}\n\n## {h[1]}\n\n- {facts[1]}\n- {facts[2]}\n\n## {h[2]}\n\n1. **{quiz[0]}**\n\n{options}\n\n"
            f"2. **{gap[0]}**\n\n   {gap[1]}\n\n## {h[3]}\n\n- {check}\n\n## {h[4]}\n\n1. a) {quiz[1]}\n2. {answer}\n")


def main(base: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"))
        for language, (title, brief, change, *sheet) in TEXT.items():
            context = browser.new_context(viewport={"width": 1280, "height": 1100}, reduced_motion="reduce")
            context.route(lambda url: not url.startswith(base), lambda route: route.abort())  # nothing leaves this machine
            # A local installation has no Resource Bank: answer as a configured one with nothing published yet.
            context.route("**/api/projects/*/banc", lambda route: route.fulfill(json={}))
            page = context.new_page()
            page.add_init_script(f"localStorage.setItem('educrea.locale', '{language}')")
            api = context.request
            origin = {"Origin": base}
            session = api.post(f"{base}/api/auth/register", headers=origin,
                               data={"email": f"guide-{uuid.uuid4().hex[:8]}@example.org", "password": "a-long-test-password"}).json()

            def shot(name: str, selector: str, bottom: bool = False) -> None:
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(700)
                box = page.locator(selector).first.bounding_box()
                top = box["y"] + box["height"] + 16 - 800 if bottom else box["y"] - 16
                clip = {"x": 0, "y": max(0, top), "width": 1280, "height": 800}
                Image.open(io.BytesIO(page.screenshot(clip=clip, full_page=True))).convert("RGB").save(OUT / f"{name}-{language}.webp", quality=82, method=6)

            page.goto(f"{base}/projects?nuevo=1")
            page.wait_for_selector(".choice-grid")
            shot("crear", ".create-card")

            headers = {**origin, "X-CSRF-Token": api.get(f"{base}/api/auth/me").json().get("csrf_token", session["csrf_token"])}
            project = f"/projects/{api.post(f'{base}/api/projects', headers=headers, data={'title': title}).json()['id']}"
            fields = {"title": title, "language": language, "level": "primaria", "instructions": brief, "answer_key": True}
            made = api.post(f"{base}/api{project}/template", headers=headers, data={"template": "ficha", "brief": fields})
            assert made.ok, made.text()
            content = worksheet(title, *sheet)
            file = next((f for f in api.get(f"{base}/api{project}/files").json() if f["path"] == "ficha.md"), None)
            saved = (api.put(f"{base}/api{project}/files/{file['id']}", headers=headers, data={"content": content, "expected_version": file["version"]}) if file
                     else api.post(f"{base}/api{project}/files", headers=headers, data={"path": "ficha.md", "content": content}))
            assert saved.ok, saved.text()

            page.goto(base + project)
            page.wait_for_selector("#pane-preview iframe")
            shot("encargo", ".project-bar")
            page.click("#tab-assistant")
            page.locator("#pane-assistant textarea").first.fill(change)
            page.evaluate("document.activeElement.blur()")
            shot("cambios", ".project-bar")
            page.click("#tab-export")
            shot("descargar", "#pane-export", bottom=True)  # the worksheet buttons are at the end
            context.close()
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:5173")
