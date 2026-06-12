import os
import platform
from typing import Dict, List, Tuple

import cv2
import numpy as np
import pytesseract
from pytesseract import TesseractError, TesseractNotFoundError


# Auto-detect common Windows Tesseract installation path.
# Users can also set TESSERACT_CMD environment variable.
def configure_tesseract() -> None:
    env_path = os.getenv("TESSERACT_CMD")
    if env_path and os.path.exists(env_path):
        pytesseract.pytesseract.tesseract_cmd = env_path
        return

    if platform.system().lower() == "windows":
        common_path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        if os.path.exists(common_path):
            pytesseract.pytesseract.tesseract_cmd = common_path


configure_tesseract()


def build_unsafe_result(
    reason: str,
    message: str,
    blur_score: float = 0.0,
    glare_ratio: float = 0.0,
    extra_reasons: List[str] | None = None,
) -> Dict:
    reasons = [reason]
    if extra_reasons:
        reasons.extend(extra_reasons)

    return {
        "text": "",
        "confidence": 0.0,
        "blur_score": round(blur_score, 2),
        "glare_ratio": round(glare_ratio, 3),
        "quality_status": "UNSAFE",
        "quality_reasons": reasons,
        "message": message,
    }


def calculate_blur_score(image: np.ndarray) -> float:
    """Higher score means sharper image. Very low score means blurry."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def detect_glare_ratio(image: np.ndarray) -> float:
    """Simple glare detection using ratio of very bright pixels."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    bright_pixels = np.sum(gray > 245)
    total_pixels = gray.size
    return float(bright_pixels / total_pixels)


def preprocess_image(image_path: str) -> Tuple[np.ndarray, float, float]:
    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(f"Unable to read image: {image_path}")

    blur_score = calculate_blur_score(image)
    glare_ratio = detect_glare_ratio(image)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Resize makes digital display text easier for OCR.
    gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)

    # Contrast enhancement.
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray = clahe.apply(gray)

    # Light denoising.
    gray = cv2.GaussianBlur(gray, (3, 3), 0)

    # Adaptive threshold handles different lighting conditions better than a fixed threshold.
    processed = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        2,
    )

    return processed, blur_score, glare_ratio


def extract_text_with_confidence(image_path: str) -> Dict:
    processed, blur_score, glare_ratio = preprocess_image(image_path)

    # psm 6 assumes a block of text. Good starting point for display readings.
    config = "--psm 6 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz./:%°- "

    try:
        data = pytesseract.image_to_data(
            processed,
            output_type=pytesseract.Output.DICT,
            config=config,
        )
    except TesseractNotFoundError:
        return build_unsafe_result(
            reason="OCR_ENGINE_NOT_CONFIGURED",
            message=(
                "Tesseract OCR is not installed or is not available in PATH. "
                "Install Tesseract or set TESSERACT_CMD, then retry."
            ),
            blur_score=blur_score,
            glare_ratio=glare_ratio,
        )
    except TesseractError as exc:
        return build_unsafe_result(
            reason="OCR_ENGINE_ERROR",
            message=f"Tesseract OCR failed: {exc}",
            blur_score=blur_score,
            glare_ratio=glare_ratio,
        )

    words = []
    confidences = []

    for i, raw_text in enumerate(data.get("text", [])):
        text = str(raw_text).strip()
        raw_conf = data.get("conf", [])[i]

        try:
            conf = float(raw_conf)
        except Exception:
            conf = -1.0

        if text and conf > 0:
            words.append(text)
            confidences.append(conf)

    extracted_text = " ".join(words).strip()
    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

    quality_status = "OK"
    quality_reasons = []

    # These thresholds are practical defaults. Adjust after testing real sample images.
    if blur_score < 80:
        quality_status = "UNSAFE"
        quality_reasons.append("BLURRY_IMAGE")

    if glare_ratio > 0.20:
        quality_status = "UNSAFE"
        quality_reasons.append("GLARE_DETECTED")

    if avg_confidence < 60:
        quality_status = "UNSAFE"
        quality_reasons.append("LOW_OCR_CONFIDENCE")

    if not extracted_text:
        quality_status = "UNSAFE"
        quality_reasons.append("EMPTY_OCR_RESULT")

    return {
        "text": extracted_text,
        "confidence": round(avg_confidence, 2),
        "blur_score": round(blur_score, 2),
        "glare_ratio": round(glare_ratio, 3),
        "quality_status": quality_status,
        "quality_reasons": quality_reasons,
    }
