"""OpenCV antes de Gemini: control de calidad, contraste, QR y tapado básico del nombre.

Si la foto no pasa el control, se pide otra y no se gasta una llamada a Gemini.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

BLUR_MIN = 60.0  # varianza del Laplaciano
DARK_MAX = 0.45  # fracción de píxeles muy oscuros
BRIGHT_MAX = 0.60  # fracción de píxeles quemados
NAME_BAND = 0.12  # franja superior que se tapa (formato de hoja AulaPlan)


@dataclass
class Quality:
    ok: bool
    blur: float
    dark: float
    bright: float
    reasons: list[str]

    def as_dict(self) -> dict:
        return {"ok": self.ok, "blur": round(self.blur, 1), "dark": round(self.dark, 3),
                "bright": round(self.bright, 3), "reasons": self.reasons}


def decode(data: bytes) -> np.ndarray | None:
    arr = np.frombuffer(data, dtype=np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def check_quality(img: np.ndarray) -> Quality:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    dark = float((gray < 40).mean())
    bright = float((gray > 250).mean())
    reasons = []
    if blur < BLUR_MIN:
        reasons.append("La foto está borrosa. Toma otra con el celular quieto.")
    if dark > DARK_MAX:
        reasons.append("Hay demasiada sombra. Busca más luz.")
    if bright > BRIGHT_MAX:
        reasons.append("Hay demasiado brillo o reflejo.")
    return Quality(ok=not reasons, blur=blur, dark=dark, bright=bright, reasons=reasons)


def read_qr(img: np.ndarray) -> str | None:
    det = cv2.QRCodeDetector()
    txt, _, _ = det.detectAndDecode(img)
    return txt.strip() or None if txt else None


def prepare_for_gemini(img: np.ndarray) -> bytes:
    """Contraste (CLAHE), tapa la franja del nombre y comprime a JPEG. Es lo único que va a Gemini."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    l_ch = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l_ch)
    out = cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
    h, w = out.shape[:2]
    band = int(h * NAME_BAND)
    # Tapa la franja del nombre, deja visible la esquina derecha donde va el QR/código.
    out[:band, : int(w * 0.65)] = 255
    scale = min(1.0, 1600 / max(h, w))
    if scale < 1.0:
        out = cv2.resize(out, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise ValueError("No se pudo comprimir la imagen")
    return buf.tobytes()
