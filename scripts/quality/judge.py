"""Scores a battery run: mechanical checks plus a critical review by a model with reasoning enabled.

Needs EDUCREA_AZURE_API_KEY, EDUCREA_AZURE_BASE_URL and EDUCREA_AZURE_MODEL. Usage: python scripts/quality/judge.py LABEL
The score is only a guide to compare runs: read the materials before drawing conclusions.
"""
import collections, concurrent.futures as cf, json, os, pathlib, re, sys
import httpx

OUT = pathlib.Path(os.environ.get("EDUCREA_QUALITY_OUT", "/tmp/educrea-quality")) / sys.argv[1]
CRITERIA = ("rigor", "stage", "pedagogy", "language", "usable")
RUBRIC = """Eres un inspector educativo muy exigente y especialista en la etapa indicada. Revisa el material que una herramienta ha
generado para un docente en España. Resuelve tú cada ejercicio y comprueba cada solución, dato, fecha, traducción y cálculo.
Puntúa de 1 a 10 (10 = publicable en una editorial sin tocar; 7 = útil con retoques; 5 = flojo; 3 = con errores que obligan a rehacer):
- rigor: exactitud de contenidos y soluciones; sin ambigüedades ni varias respuestas válidas no previstas.
- stage: ajuste a la edad, al curso y al currículo de la etapa (ni infantil de más ni de menos), autonomía lectora, contexto real en FP,
  nivel MCER y uso comunicativo en idiomas.
- pedagogy: exige pensar (no solo recordar), progresión, distractores basados en errores típicos, retroalimentación que enseña.
- language: corrección y naturalidad en la lengua pedida (valenciano normativo de la AVL cuando sea valenciano; en idiomas, lengua meta).
- usable: listo para el aula: consigna clara, extensión adecuada, cumple todo el encargo.
Devuelve SOLO JSON: {"rigor":n,"stage":n,"pedagogy":n,"language":n,"usable":n,"errors":["errores objetivos, citando el texto"],
"improve":["mejoras más importantes, máximo 4"]}. En errors pon solo errores comprobados, no preferencias."""


def content(result):
    files = result["files"]
    template = result["case"].get("template")
    if template in ("ficha", "calculo"):
        return files.get("ficha.md", "")
    if template:
        return files.get("datos.js", "")
    if result["case"].get("kind") == "situacion":
        return files.get("situacion.md", "")
    return "\n\n".join(f"/* {p} */\n{files[p]}" for p in ("index.html", "script.js", "style.css") if p in files)


def mechanical(result):
    notes, text = [], content(result)
    match = re.match(r"^\s*window\.EDUCREA_DATA\s*=\s*(\{.*\})\s*;?\s*$", text, re.S)
    if match:
        data = json.loads(match.group(1))
        questions = list(data.get("questions") or [])
        for block in data.get("blocks") or []:
            questions += block.get("questions") or []
        questions += [s["question"] for s in data.get("sections") or [] if s.get("question")]
        if len(questions) >= 4:
            spots = collections.Counter(q["answer"] for q in questions)
            if spots.most_common(1)[0][1] > len(questions) * 0.6:
                notes.append(f"respuesta correcta casi siempre en la misma posición {dict(spots)}")
            longest = sum(1 for q in questions if len(q["options"][q["answer"]]) > 1.15 * max(
                len(o) for i, o in enumerate(q["options"]) if i != q["answer"]))
            if longest > len(questions) * 0.5:
                notes.append(f"la correcta es la opción más larga en {longest}/{len(questions)}")
        count = len(questions) or len(data.get("items") or data.get("pairs") or data.get("cards") or data.get("statements") or [])
        notes.append(f"ítems={count}")
    notes.append(f"palabras={len(text.split())}")
    return notes


def judge(path):
    result = json.loads(path.read_text())
    if not content(result).strip() or not result["ok"]:  # an unusable material counts as 0
        return result["id"], None, [str(result.get("error") or result.get("problems") or result.get("last_event") or "sin material")]
    case = result["case"]
    prompt = (f"{RUBRIC}\n\nENCARGO: {json.dumps(case['brief'], ensure_ascii=False)}\nTIPO: {case.get('template') or case.get('kind')}"
              + ("\nLa plantilla interactiva desordena, corrige y dibuja; en 'ordenar', items va en el orden correcto a propósito; "
                 "en 'emparejar', varias parejas pueden compartir la misma respuesta y se corrige por el texto."
                 if case.get("template") else "") + f"\n\nMATERIAL:\n{content(result)}")
    response = httpx.post(os.environ["EDUCREA_AZURE_BASE_URL"] + "/chat/completions", timeout=300,
                          headers={"api-key": os.environ["EDUCREA_AZURE_API_KEY"]},
                          json={"model": os.environ["EDUCREA_AZURE_MODEL"], "reasoning_effort": "high",
                                "max_completion_tokens": 24000, "response_format": {"type": "json_object"},
                                "messages": [{"role": "user", "content": prompt}]})
    response.raise_for_status()
    data = response.json()
    review = json.loads(data["choices"][0]["message"]["content"])
    review["usage"] = data["usage"]
    path.with_suffix(".review").write_text(json.dumps(review, ensure_ascii=False, indent=1))
    return result["id"], review, mechanical(result)


if __name__ == "__main__":
    only = set(sys.argv[2:])
    paths = [p for p in sorted(OUT.glob("*.json")) if not only or p.stem in only]
    totals, tokens = collections.defaultdict(list), [0, 0]
    with cf.ThreadPoolExecutor(6) as pool:
        for name, review, notes in pool.map(judge, paths):
            if review is None:
                print(f"{name:20} SIN MATERIAL {notes[0][:200]}"); totals["mean"].append(0); continue
            scores = [review[c] for c in CRITERIA]
            for c, s in zip(CRITERIA, scores): totals[c].append(s)
            totals["mean"].append(sum(scores) / len(scores))
            tokens[0] += review["usage"]["prompt_tokens"]; tokens[1] += review["usage"]["completion_tokens"]
            print(f"{name:20} {scores} {'; '.join(notes)}")
            for e in review["errors"][:4]: print("      ERR", str(e)[:260])
    print("MEDIA", {k: round(sum(v) / len(v), 2) for k, v in totals.items()}, "tokens", tokens)
