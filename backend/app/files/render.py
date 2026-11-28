"""Archivos finales a partir del JSON aprobado: PDF, Word, PNG/JPG (plantilla fija) y TXT.

La infografía se dibuja con una plantilla fija: no se usa generación de imágenes con IA.
"""
from __future__ import annotations

import io
import textwrap

from PIL import Image, ImageDraw, ImageFont

PRIMARY = (11, 107, 93)
INK = (36, 31, 27)
MINT = (215, 239, 233)
AMBER = (252, 235, 203)
PAPER = (251, 248, 243)


def _source(it: dict) -> str:
    if it.get("document") and it.get("page"):
        return f"Fuente: {it['document']} · p. {it['page']}"
    return "Fuente: sin evidencia en tus PDF"


def to_pdf(title: str, subtitle: str, content: dict, *, large: bool = False, with_answers: bool = False) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=title, leftMargin=50, rightMargin=50)
    ss = getSampleStyleSheet()
    body = ss["BodyText"]
    if large:
        body.fontSize, body.leading = 18, 24
    story = [Paragraph(title, ss["Title"]), Paragraph(subtitle, ss["Italic"]), Spacer(1, 12)]
    for idea in content.get("key_ideas") or []:
        story.append(Paragraph("• " + idea, body))
    for i, it in enumerate(content.get("items") or [], start=1):
        story.append(Paragraph(f"{it['text']}", body))
        if with_answers and it.get("answer"):
            story.append(Paragraph(f"Respuesta: {it['answer']}", ss["Italic"]))
        story.append(Paragraph(_source(it), ss["Italic"]))
        story.append(Spacer(1, 8))
    if content.get("audio_script"):
        story.append(Paragraph(content["audio_script"], body))
    if content.get("alt_text"):
        story += [Spacer(1, 8), Paragraph("Texto alternativo: " + content["alt_text"], ss["Italic"])]
    doc.build(story)
    return buf.getvalue()


def to_docx(title: str, subtitle: str, content: dict) -> bytes:
    from docx import Document

    d = Document()
    d.add_heading(title, 0)
    d.add_paragraph(subtitle).italic = True
    for idea in content.get("key_ideas") or []:
        d.add_paragraph(idea, style="List Bullet")
    for it in content.get("items") or []:
        d.add_paragraph(it["text"])
        d.add_paragraph(_source(it)).runs[0].italic = True
    if content.get("audio_script"):
        d.add_paragraph(content["audio_script"])
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def infographic(title: str, content: dict, *, high_contrast: bool = False, fmt: str = "PNG") -> bytes:
    ideas = (content.get("key_ideas") or [it["text"] for it in content.get("items", [])])[:5]
    W, H = 1600, 900
    bg = (255, 255, 255) if high_contrast else PAPER
    img = Image.new("RGB", (W, H), bg)
    dr = ImageDraw.Draw(img)
    dr.text((60, 50), title, font=_font(54), fill=(0, 0, 0) if high_contrast else INK)
    n = max(1, len(ideas))
    gap = 30
    bw = (W - 120 - gap * (n - 1)) // n
    for i, idea in enumerate(ideas):
        x = 60 + i * (bw + gap)
        fill = (255, 255, 255) if high_contrast else (MINT if i % 2 == 0 else AMBER)
        dr.rounded_rectangle((x, 180, x + bw, 760), radius=28, fill=fill,
                             outline=(0, 0, 0) if high_contrast else None, width=6 if high_contrast else 0)
        dr.ellipse((x + 30, 210, x + 110, 290), fill=PRIMARY)
        dr.text((x + 58, 222), str(i + 1), font=_font(44), fill=(255, 255, 255))
        wrapped = textwrap.fill(idea, width=max(12, bw // 22))
        dr.multiline_text((x + 30, 320), wrapped, font=_font(34), fill=INK, spacing=10)
    src = content.get("source_label") or ""
    if src:
        dr.text((60, 810), src, font=_font(28), fill=(94, 86, 78))
    buf = io.BytesIO()
    img.save(buf, format=fmt, quality=90)
    return buf.getvalue()


def to_txt(title: str, content: dict) -> bytes:
    lines = [title, ""]
    lines += [f"- {i}" for i in content.get("key_ideas") or []]
    for it in content.get("items") or []:
        lines += [it["text"], _source(it), ""]
    if content.get("alt_text"):
        lines += ["Texto alternativo:", content["alt_text"]]
    if content.get("audio_script"):
        lines += [content["audio_script"]]
    return "\n".join(lines).encode("utf-8")
