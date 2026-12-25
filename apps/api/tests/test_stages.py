import json

import pytest

from educrea_api.services import stages, templates
from educrea_api.services.ai import engine


def quiz(answers, options=4):
    return templates.data_js({"title": "T", "questions": [
        {"text": f"Pregunta {i}", "options": [f"{i}-{o}" for o in range(options)], "answer": a, "feedback": "f"}
        for i, a in enumerate(answers)]})


@pytest.mark.parametrize("level", ["infantil", "primaria", "secundaria", "bachillerato", "fp", "idiomas"])
def test_every_stage_has_its_own_rules_and_the_course_reaches_the_prompt(level):
    text = stages.rules({"level": level, "language": "va", "course": "CURS-X", "area": "AREA-Y"})
    assert stages.STAGES[level][1] in text and len(stages.STAGES[level][1]) > 200
    assert "CURS-X" in text and "AREA-Y" in text and "valenciano normativo" in text
    assert engine.LEVEL_NAMES[level] == stages.level_name(level)


def test_no_brief_means_no_stage_rules_and_unknown_levels_do_not_fail():
    assert stages.rules(None) == ""
    assert "doctorado" in stages.rules({"level": "doctorado"})
    assert "valenciano normativo" not in stages.rules({"level": "primaria", "language": "es"})


def test_answers_in_the_same_position_are_spread_without_changing_the_right_option():
    before = templates.parse_data(quiz([0] * 8))["questions"]
    content = templates.balance_answers(quiz([0] * 8))
    after = templates.parse_data(content)["questions"]
    spots = [q["answer"] for q in after]
    assert sorted(spots) == [0, 0, 1, 1, 2, 2, 3, 3]  # every position once per round, whatever the questions say
    for old, new in zip(before, after):
        assert old["options"][old["answer"]] == new["options"][new["answer"]]
        assert sorted(old["options"]) == sorted(new["options"])
    assert templates.balance_answers(content) == content


def test_balanced_fixed_order_and_broken_data_are_left_alone():
    assert templates.balance_answers(quiz([0, 1, 2, 3])) == quiz([0, 1, 2, 3])
    fixed = templates.data_js({"questions": [{"text": "a", "options": ["x", "Todas las anteriores"], "answer": 1}] * 4})
    assert templates.parse_data(templates.balance_answers(fixed)) == templates.parse_data(fixed)
    assert templates.balance_answers("window.EDUCREA_DATA = {") == "window.EDUCREA_DATA = {"


@pytest.mark.parametrize("raw, expected", [
    (r"\(x^2\)", r"\(x^2\)"), (r"\frac{1}{2}", r"\frac{1}{2}"), (r"3 \times 4", r"3 \times 4"),
    (r"C:\\temp", r"C:\temp"), (r"a\nb\t\"c\"", 'a\nb\t"c"'), (r"\u00f1", "ñ"), (r"\nequivale", "\nequivale"),
    (r"/\\d+/", r"/\d+/"),
])
def test_single_backslashes_from_the_model_do_not_break_the_answer(raw, expected):
    text = '{"summary":"s","changes":[{"path":"ficha.md","content":"' + raw + '"}]}'
    assert engine.parse_draft(text).changes[0].content == expected


@pytest.mark.parametrize("brief, expected", [
    ({"level": "idiomas", "course": "Francés B1"}, "francés"), ({"level": "idiomas", "course": "B2", "title": "English tenses"}, "inglés"),
    ({"level": "idiomas", "course": "Alemany A1"}, "alemán"), ({"level": "secundaria", "area": "Francés"}, "francés"),
    ({"level": "secundaria", "area": "Historia", "instructions": "La Revolución vista por un viajero inglés"}, None),
    ({"level": "primaria", "area": "Valencià"}, None),
])
def test_the_language_being_learnt_is_found_in_the_brief(brief, expected):
    assert stages.target_language(brief) == expected


def test_language_materials_are_written_in_the_language_being_learnt():
    brief = {"title": "Lyon", "language": "es", "level": "idiomas", "course": "Francés B1", "instructions": "Lectura"}
    text = templates.instruction("lectura", brief, engine.brief_instruction(brief, with_files=False))
    assert "Escribe en francés, NO en castellano" in text and "debe estar en castellano" not in text
    assert "van también en francés" in text
    assert "van en castellano" in stages.writing_rule({**brief, "course": "Francés A1"}, "castellano")
    assert stages.writing_rule({"language": "en", "level": "idiomas", "course": "Anglés B2"}, "inglés").endswith("en inglés.")


def test_early_years_templates_use_large_buttons_and_other_stages_do_not():
    for template in ("emparejar", "clasificar"):
        early = templates.initial_files(template, {"title": "Animals", "language": "va", "level": "infantil"})
        assert templates.parse_data(early["datos.js"])["accessibility"]["early"] is True
        assert templates.validate_data(template, early["datos.js"]) == []
        assert "E.choices(select" in early["script.js"]
        primary = templates.initial_files(template, {"title": "Animals", "language": "va", "level": "primaria"})
        assert "early" not in templates.parse_data(primary["datos.js"])["accessibility"]


def test_learning_situations_without_sources_do_not_quote_the_curriculum_from_memory():
    from educrea_api.services.ai import sections
    brief = {"title": "Menú", "language": "va", "level": "fp"}
    prompt = sections.section_prompt(brief, "Competencias específicas y criterios de evaluación", "", None)
    assert "No escribas códigos" in prompt and stages.CURRICULUM_NOTICE["va"] in prompt and "resultados de aprendizaje" in prompt
    assert stages.CURRICULUM_NOTICE["va"] not in sections.section_prompt(brief, "Saberes básicos", "", None)
    assert "No escribas códigos" not in sections.section_prompt(brief, "Saberes básicos", "", [])


@pytest.mark.parametrize("tail", ["}", "\n{\"summary\":\"otra\",\"changes\":[]}", "]}"])
def test_text_after_the_first_complete_object_is_ignored(tail):
    text = '{"summary":"s","changes":[{"path":"ficha.md","content":"Hola {x}"}]}' + tail
    assert engine.parse_draft(text).changes[0].content == "Hola {x}"


def test_pictures_to_circle_or_count_are_printed_large_and_text_is_not():
    from educrea_api.services import worksheet
    source = ("# T\n\n## Objetivo\n\nContar 🍎 rojas.\n\n## Recuerda\n\n- Cuenta.\n\n## Actividades\n\n1. **Rodea.**\n\n   🍎🍎\n\n"
              "2. **Une.**\n\n   | Número | Grupo |\n   |---|---|\n   | 3️⃣ | 🖍️🖍️🖍️ |\n   | 3 | → |\n\n## Fin\n\n- Sé contar.\n")
    html = worksheet.worksheet_body("ficha.md", source, "es")
    assert '<span class="pictures">🍎🍎</span>' in html and '<span class="pictures">🖍️🖍️🖍️</span>' in html
    assert '<span class="pictures">3️⃣</span>' in html and '<span class="pictures">3</span>' not in html
    assert "Contar 🍎 rojas." in html


def test_a_real_line_break_inside_a_string_is_repaired():
    text = '{"summary":"s","changes":[{"path":"ficha.md","content":"Una línea\nOtra\tcolumna"}]}'
    assert "\n" in text and engine.parse_draft(text).changes[0].content == "Una línea\nOtra\tcolumna"


def test_annexes_are_found_and_kept_inside_the_materials_section():
    from educrea_api.services.ai import sections
    assert sections.announced("Annex 1: cas; annexos 2 i 3; Annexos 5-6; Annex 4 i 9 taules", "va") == [1, 2, 3, 4, 5, 6]
    parts = sections.annex_parts("Intro\n# Annex 1. Cas\n\n## Dades\n\n" + "a" * 50 + "\n\n### Annex 2: buit\n\nres", "va")
    assert list(parts) == [1] and parts[1].startswith("### Annex 1. Cas\n\n#### Dades")
    body = sections.join_annexes("Text\n\n## Annexos\n\n### Annex 1 vell", parts, "va")
    assert body.count("## Annexos") == 1 and "vell" not in body
    document = sections.join("T", "", {"Materiales y recursos": body}, "va")
    assert sections.split(document)[1]["Materiales y recursos"] == body
    brief = {"title": "Pis", "language": "es", "level": "idiomas", "course": "Francés B1"}
    prompt = sections.annex_prompt(brief, sections.split(document)[1], [1, 3], None)
    assert "exactamente estos: Anexo 1, Anexo 3." in prompt and "LENGUA META" in prompt
    assert "Anexo N" in sections.section_prompt(brief, "Secuencia de sesiones", "", None, annexes=True)
    assert "Anexo N" not in sections.section_prompt(brief, "Secuencia de sesiones", "", None)


def test_the_answer_key_keeps_a_heading_the_export_recognises():
    from educrea_api.services.ai import sections
    text = "### Anexo 1: x\n\n#### Teacher-read script\n\n" + "a" * 50 + "\n\n| a |\nn|---|\n| b |\n\n### Pour le docente : solution\n\nOui"
    part = sections.annex_parts(text, "es")[1]
    assert "| a |\n|---|\n| b |" in part
    assert "#### Para el docente: solución\n\nOui" in part and "#### Teacher-read script" in part
