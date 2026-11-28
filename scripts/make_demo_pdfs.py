"""Genera los PDF ficticios de las sesiones de demo (texto propio del equipo, sin licencias de terceros).

Uso: python scripts/make_demo_pdfs.py  (escribe en data/pdfs/)
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

OUT = Path(__file__).resolve().parent.parent / "data" / "pdfs"

DOCS: dict[str, list[tuple[str, list[str]]]] = {
    "Fracciones_Sesion4.pdf": [
        ("Sesión 4: fracciones", ["Material ficticio de demostración para AulaPlan. Una fracción representa partes iguales de un todo: el numerador indica cuántas partes se toman y el denominador en cuántas partes iguales se dividió la unidad."]),
        ("Fracciones equivalentes", ["Dos fracciones son equivalentes si representan la misma cantidad. Para obtener una fracción equivalente se multiplica o se divide el numerador y el denominador por el mismo número. Ejemplo: 2/3 = 4/6 = 6/9.", "Error frecuente: multiplicar solo el numerador. 2/3 no es igual a 4/3."]),
        ("Suma con distinto denominador", ["Para sumar fracciones con distinto denominador primero se busca un denominador común, por ejemplo el mínimo común múltiplo de los denominadores.", "Ejemplo resuelto: 1/2 + 1/3. El común es 6. 1/2 = 3/6 y 1/3 = 2/6. Entonces 3/6 + 2/6 = 5/6.", "Error frecuente: sumar numeradores y denominadores, 1/2 + 1/3 = 2/5. Esto es incorrecto porque las partes no son del mismo tamaño."]),
        ("Más ejemplos de suma", ["Ejemplo: 3/4 + 1/6. El mínimo común múltiplo de 4 y 6 es 12. 3/4 = 9/12 y 1/6 = 2/12. La suma es 11/12.", "Ejemplo: 2/5 + 1/2. El común es 10. 4/10 + 5/10 = 9/10.", "Ejercicio sugerido: completa 3/5 + 1/10 = __/10 + 1/10 = __/10."]),
        ("Simplificar fracciones", ["Simplificar es dividir el numerador y el denominador entre su máximo común divisor. Ejemplo: 6/16 se simplifica dividiendo entre 2 y queda 3/8.", "Error frecuente: dejar el resultado sin simplificar."]),
        ("Problemas con fracciones", ["Rosa comió 1/2 de una pizza y Luis 1/3. Para saber qué parte comieron entre los dos se suma 1/2 + 1/3 = 5/6.", "En la tienda del barrio, un kilo de arroz se reparte en bolsas de 1/4 y de 1/2 kilo. Para plantear el problema primero se identifica la operación y luego se busca el denominador común."]),
    ],
    "Guia_docente_fracciones.pdf": [
        ("Guía docente: fracciones", ["Material ficticio de demostración. Esta guía propone actividades grupales para reforzar la suma de fracciones con distinto denominador."]),
        ("Actividad grupal", ["En parejas, repartan una barra de chocolate dibujada en 12 partes y representen 1/4 + 1/6. Luego expliquen al grupo por qué no se suman los denominadores.", "Ejemplo para la pizarra: 3/4 + 1/6 = 9/12 + 2/12 = 11/12."]),
    ],
    "Algebra_Unidad3.pdf": [
        ("Unidad 3: ecuaciones de primer grado", ["Material ficticio de demostración. Una ecuación de primer grado tiene una incógnita con exponente uno. Para resolverla se despeja la incógnita aplicando la misma operación a ambos lados.", "Ejemplo: 2x + 5 = 17. Restamos 5: 2x = 12. Dividimos entre 2: x = 6."]),
        ("Ecuaciones con paréntesis", ["Ejemplo: 3(x - 2) = 12. Aplicamos la propiedad distributiva: 3x - 6 = 12. Sumamos 6: 3x = 18. x = 6.", "Error frecuente: multiplicar solo el primer término del paréntesis."]),
        ("Problemas", ["El doble de un número más 4 es 20. Planteamos 2x + 4 = 20, entonces x = 8."]),
    ],
    "Geometria_Areas.pdf": [
        ("Áreas de triángulos y cuadriláteros", ["Material ficticio de demostración. El área del rectángulo es base por altura. Un rectángulo de 7 m por 4 m tiene 28 metros cuadrados.", "El área del triángulo es base por altura entre dos. Un triángulo de base 8 cm y altura 5 cm tiene 20 centímetros cuadrados."]),
        ("Trapecio", ["El área del trapecio es la suma de las bases por la altura entre dos. Con bases 6 cm y 10 cm y altura 4 cm, el área es 32 centímetros cuadrados.", "Error frecuente: olvidar dividir entre dos."]),
    ],
    "Estadistica_Basica.pdf": [
        ("Medidas de tendencia central", ["Material ficticio de demostración. La media es la suma de los datos dividida entre la cantidad de datos. La media de 4, 7, 9 y 12 es 8.", "La moda es el dato que más se repite. En 3, 5, 5, 6, 8 la moda es 5."]),
        ("Mediana", ["La mediana es el valor central cuando los datos están ordenados. Para 2, 9, 4, 7, 5 ordenamos 2, 4, 5, 7, 9 y la mediana es 5.", "Error frecuente: no ordenar los datos antes de buscar el valor central."]),
    ],
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ss = getSampleStyleSheet()
    for name, pages in DOCS.items():
        doc = SimpleDocTemplate(str(OUT / name), pagesize=A4, title=name)
        story = []
        for i, (title, paras) in enumerate(pages):
            story.append(Paragraph(title, ss["Heading1"]))
            for p in paras:
                story += [Paragraph(p, ss["BodyText"]), Spacer(1, 10)]
            if i < len(pages) - 1:
                story.append(PageBreak())
        doc.build(story)
        print("escrito", OUT / name)


if __name__ == "__main__":
    main()
