"""What each educational stage needs from a material. Added to every AI request that belongs to a teacher's brief.

The stage changes the material, not only its topic: a 4-year-old cannot read the instruction, a vocational student
needs a workplace case and a language learner needs the text in the language being learnt.
"""
import re
import unicodedata

# Foreign languages a teacher may name in the course, subject or brief, in Spanish, Valencian/Catalan or English.
FOREIGN = {
    "inglés": r"ingles|angles|english", "francés": r"frances|french|francais", "alemán": r"aleman|alemany|german|deutsch",
    "italiano": r"italiano|italia|italian", "portugués": r"portugues|portuguese", "ruso": r"ruso|rus|russian",
    "chino": r"chino|xines|chinese", "árabe": r"arabe|arab|arabic", "japonés": r"japones|japanese",
    "neerlandés": r"neerlandes|dutch", "griego moderno": r"griego moderno|grec modern", "rumano": r"rumano|romanes|romanian",
    "español como lengua extranjera": r"espanol para extranjeros|espanyol per a estrangers|ele",
}
OWN_NAME = {"en": "inglés"}

STAGES = {
    "infantil": ("Educación Infantil", (
        "El alumnado NO sabe leer: la persona adulta lee la consigna en voz alta. Contenido visual, concreto y cercano "
        "(cuerpo, familia, animales, colores, cantidades). Entre 4 y 6 elementos, de 1 a 3 palabras cada uno. Empieza cada "
        "elemento, opción, pareja o tarjeta con un emoji inequívoco que lo represente, de modo que se pueda resolver solo "
        "mirando (el emoji sustituye a la foto: nunca escribas el nombre repetido para representar cantidades, usa "
        "🍎🍎🍎). No combines emojis para inventar un dibujo, ni uses el mismo para dos cosas distintas ni un emoji que no represente bien el elemento: si no "
        "existe (por ejemplo, la cría de un animal), elige otros elementos o añade una pista visual clara. Acciones "
        "posibles en papel: rodear, tachar, unir, repasar, colorear, dibujar o pegar; no pidas escribir frases ni "
        "rellenar tablas de texto. Con 3 años, 3 o 4 elementos y una sola idea por ficha. Para «unir», una pareja por "
        "elemento, sin repetir ninguno. Círculo, cuadrado y triángulo son formas planas: usa objetos planos (una señal, una "
        "galleta), no una pelota. Consignas de una sola acción, máximo 8 palabras. Tono de juego y sin nota. Propón "
        "manipulación con objetos reales, movimiento o conversación siempre que el formato lo permita.")),
    "primaria": ("Educación Primaria", (
        "Ajusta la lectura al curso: 1.º-2.º, frases de hasta 8 palabras, una idea por frase, 5-8 ítems y apoyo de emojis "
        "claros; 3.º-4.º, frases de hasta 14 palabras y 6-10 ítems; 5.º-6.º, párrafos breves, vocabulario del área "
        "explicado al aparecer y 8-12 ítems. Parte de situaciones de la vida del alumnado (casa, barrio, escuela, juego) y "
        "de lo concreto a lo abstracto. Combina reconocer, aplicar y explicar con las propias palabras.")),
    "secundaria": ("Educación Secundaria Obligatoria (ESO)", (
        "Trata al alumnado como adolescente: nada infantil. Usa la terminología de la materia con precisión y contextos "
        "actuales y creíbles. Entre 8 y 12 ítems. Como mucho un tercio de recuerdo directo; el resto, aplicar a un caso, "
        "interpretar datos, relacionar causas o detectar errores. En 1.º-2.º, un paso por ítem; en 3.º-4.º, incluye "
        "ítems de dos pasos y alguno que obligue a justificar.")),
    "bachillerato": ("Bachillerato", (
        "Nivel preuniversitario: rigor conceptual, notación y vocabulario propios de la materia, y profundidad semejante "
        "a la de las pruebas de acceso a la universidad en 2.º. Entre 8 y 12 ítems, o 4-6 problemas de varios apartados. "
        "Predominan analizar, relacionar autores o modelos, interpretar textos, gráficas y datos, resolver problemas de "
        "varios pasos y argumentar. En ciencias, da todos los datos y constantes con unidades y pide razonar el "
        "resultado; en humanidades y filosofía, trabaja con ideas y textos, y distingue posiciones próximas. Evita "
        "preguntas que se acierten sin haber estudiado.")),
    "fp": ("Formación Profesional", (
        "Todo parte de una situación de trabajo verosímil del ciclo y módulo indicados: una empresa, un cliente, una orden "
        "de trabajo, una avería, un pedido o un documento real simulado, con datos coherentes. El alumnado decide, "
        "calcula, diagnostica, ordena un procedimiento o cumplimenta un documento, como haría en su puesto. Usa el "
        "vocabulario técnico del sector y sus unidades, e integra cuando proceda prevención de riesgos, calidad, "
        "sostenibilidad y atención al cliente. Entre 8 y 12 ítems o un caso con 4-6 tareas encadenadas. Si dependen de "
        "normativa, tarifas o porcentajes que cambian, da el dato en el enunciado como «dato del caso» y no afirmes que "
        "está vigente. En la explicación, di la consecuencia práctica del error.")),
    "idiomas": ("enseñanza de idiomas (Escuela Oficial de Idiomas)", (
        "Alumnado adolescente y adulto que aprende una lengua extranjera, con el nivel MCER indicado en el curso. "
        "Ajusta vocabulario, tiempos verbales y longitud al nivel. Enfoque comunicativo: situaciones "
        "auténticas (viajes, trabajo, trámites, vida social), lengua natural y actual, registro coherente. La "
        "comprensión pregunta por idea principal, detalle, inferencia e intención, con opciones que reformulan el texto en "
        "vez de copiarlo. En gramática, cada frase da contexto suficiente para que solo valga lo previsto (en "
        "preposiciones, el lugar exacto; en tiempos verbales, el marcador temporal y si la acción está acabada), y answers "
        "recoge todas las variantes correctas (contracciones incluidas). La explicación aclara el uso, no solo la regla.")),
    "otros": ("otro nivel", ""),
}

QUALITY = (
    "CALIDAD EXIGIDA (material profesional, listo para el aula). "
    "1) Rigor: resuelve tú cada ejercicio antes de escribirlo y comprueba que la solución coincide; una sola respuesta "
    "válida salvo que se indique; datos, fechas, cálculos y ortografía revisados. Si no estás seguro de un dato, no lo "
    "uses. "
    "2) Opciones incorrectas: cada una responde a un error típico y concreto del alumnado, es plausible y tiene longitud "
    "y forma parecidas a la correcta; nada absurdo, ni «todas las anteriores». Pon 4 opciones a partir de 5.º de Primaria "
    "y 3 antes. "
    "3) Explicaciones: di por qué es correcto y aclara el error más probable, con una pista que sirva para el siguiente; "
    "no repitas solo la solución. En una ficha, el solucionario muestra los pasos de los problemas, no solo el resultado. "
    "Escribe feedback siempre que el formato lo admita. No cites opciones por su letra o posición. "
    "4) Cantidad: la indicada para la etapa y el curso, no el máximo que admita el formato; el alumnado tiene una sesión. "
    "Variedad y progresión: de lo más accesible a lo más exigente, sin dos ítems que comprueben lo mismo. "
    "5) Contexto: situaciones diversas, sin estereotipos y con lenguaje inclusivo natural. "
    "6) Coherencia: la consigna pide solo lo que el formato permite hacer (si solo se elige o se completa, no pidas razonar, "
    "configurar ni escribir) y nada en el enunciado, los emojis o el orden revela la respuesta. En huecos, la frase "
    "contiene la pista que hace única la respuesta (entre paréntesis, el verbo o la raíz si hace falta) y answers incluye "
    "todas las variantes correctas. En una ficha, los elementos de «ordenar» y «unir» aparecen DESORDENADOS. "
    "7) Simulaciones y cálculos en código: usa la solución exacta cuando exista, no una aproximación por pasos. "
    "8) Notación: texto plano con Unicode (x², √, π, ½, →, ₂); NUNCA LaTeX ni barras invertidas. "
)

VALENCIAN = (
    "Lengua: valenciano normativo de la AVL, natural y escolar (este, esta, meua, seua, hui, xiquet, faena, servici, "
    "per a + infinitivo, verbos en -isc y subjuntivos en -e/-a: cante, òmpliga, confonga); sin castellanismos ni formas solo "
    "orientales (aquest, meva, avui, nen, feina). "
)


# Without the official document, models recite curriculum codes from memory and get some of them wrong.
CURRICULUM_NOTICE = {
    "es": "Formulación orientativa: contrástala con el currículo oficial vigente antes de incorporarla a la programación.",
    "va": "Formulació orientativa: contrasta-la amb el currículum oficial vigent abans d’incorporar-la a la programació.",
    "ca": "Formulació orientativa: contrasta-la amb el currículum oficial vigent abans d’incorporar-la a la programació.",
    "en": "Indicative wording: check it against the official curriculum in force before adding it to your planning.",
}


def curriculum_rule(brief: dict, with_notice: bool) -> str:
    """For learning situations written without curriculum sources."""
    unit = ("En Formación Profesional se habla de resultados de aprendizaje y criterios de evaluación del módulo. "
            if brief.get("level") == "fp" else "")
    notice = CURRICULUM_NOTICE.get(str(brief.get("language")), CURRICULUM_NOTICE["es"])
    return ("\nCURRÍCULO: no tienes el documento oficial. No escribas códigos ni numeración (CE1, 1.1, RA2, b)…), números de "
            "decreto ni citas literales, ni presentes nada como texto oficial. Redacta con tus palabras lo que se trabaja y "
            f"cómo se observa. {unit}"
            + (f"Empieza la sección con esta línea en cursiva: «{notice}»\n" if with_notice else "\n"))


def level_name(level) -> str:
    return STAGES[level][0] if level in STAGES else str(level)


def _plain(text) -> str:
    folded = unicodedata.normalize("NFD", str(text or "").lower())
    return "".join(c for c in folded if not unicodedata.combining(c))


def target_language(brief: dict) -> str | None:
    """Foreign language being learnt. In a language school it may be named anywhere in the brief, starting with the
    course; in other stages only the subject says it («Francés»), because any brief may mention a language in passing."""
    keys = ("course", "area", "title", "instructions") if brief.get("level") == "idiomas" else ("area",)
    for key in keys:
        text = _plain(brief.get(key))
        for name, pattern in FOREIGN.items():
            if re.search(rf"\b(?:{pattern})\b", text):
                return name
    return None


def writing_rule(brief: dict, language: str) -> str:
    """Which language each part of the material is written in. `language` is the one chosen in the brief."""
    target = target_language(brief)
    if target is None or target == OWN_NAME.get(str(brief.get("language"))):
        return f"Todo el texto visible debe estar en {language}."
    beginner = brief.get("level") in ("infantil", "primaria") or re.search(r"\ba[12]\b", _plain(brief.get("course")))
    support = (f"La consigna, los títulos de sección y las explicaciones van en {language}, porque el nivel es inicial."
               if beginner else f"La consigna, los títulos y las explicaciones van también en {target}.")
    return (f"El alumnado aprende {target}: es la LENGUA META. Escribe en {target}, NO en {language}, todo lo que se "
            "practica: textos, preguntas, opciones, frases, vocabulario y ejemplos. Un material de lengua extranjera con los "
            f"textos en {language} no sirve. {support} Traduce al {language} solo si el docente pide traducción.")


def rules(brief: dict | None) -> str:
    """Stage, course and quality rules for the prompt; empty when the project has no brief."""
    if not brief:
        return ""
    level = brief.get("level")
    guide = STAGES[level][1] if level in STAGES else ""
    details = [f"{label}: {str(brief.get(key)).strip()[:120]}" for key, label in
               (("course", "Curso"), ("area", "Área, materia o módulo")) if str(brief.get(key) or "").strip()]
    return ("\nETAPA: " + level_name(level) + ". " + (". ".join(details) + ". " if details else "") + guide
            + " Si el docente pide otra cosa (cantidad, formato, dificultad), manda el docente.\n" + QUALITY
            + (VALENCIAN if brief.get("language") == "va" else "") + "\n")
