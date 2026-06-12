import base64
import json
import mimetypes
import os
import platform
import re
import sys
from importlib import import_module
from pathlib import Path
from typing import Any, Dict, List, Tuple

cv2: Any = None
np: Any = None
pytesseract: Any = None
OCR_IMPORT_ERRORS: dict[str, str] = {}


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_VENV = PROJECT_ROOT / "venv"
PROJECT_VENV_SITE_PACKAGES = PROJECT_VENV / "Lib" / "site-packages"
PROJECT_VENV_SCRIPTS = PROJECT_VENV / "Scripts"


def add_project_venv_to_import_path() -> None:
    if not PROJECT_VENV_SITE_PACKAGES.exists():
        return

    site_packages = str(PROJECT_VENV_SITE_PACKAGES)
    if site_packages not in sys.path:
        sys.path.insert(0, site_packages)

    if platform.system().lower() == "windows":
        dll_candidates = [
            PROJECT_VENV_SCRIPTS,
            PROJECT_VENV_SITE_PACKAGES / "numpy.libs",
            PROJECT_VENV_SITE_PACKAGES / "cv2",
        ]
        for dll_path in dll_candidates:
            if dll_path.exists():
                os.environ["PATH"] = f"{dll_path}{os.pathsep}{os.environ.get('PATH', '')}"
                if hasattr(os, "add_dll_directory"):
                    try:
                        os.add_dll_directory(str(dll_path))
                    except OSError:
                        pass


add_project_venv_to_import_path()


def load_optional_module(import_name: str, package_name: str) -> Any:
    try:
        return import_module(import_name)
    except ModuleNotFoundError as exc:
        OCR_IMPORT_ERRORS[package_name] = str(exc)
        return None


cv2 = load_optional_module("cv2", "opencv-python")
np = load_optional_module("numpy", "numpy")
pytesseract = load_optional_module("pytesseract", "pytesseract")

if pytesseract is not None and os.name == "nt":
    pytesseract.pytesseract.tesseract_cmd = os.getenv(
        "TESSERACT_CMD",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    )


requests = load_optional_module("requests", "requests")

# Auto-detect common Windows Tesseract installation path.
# Users can also set TESSERACT_CMD environment variable.
def configure_tesseract() -> None:
    if pytesseract is None:
        return

    env_path = os.getenv("TESSERACT_CMD")
    if env_path and os.path.exists(env_path):
        pytesseract.pytesseract.tesseract_cmd = env_path
        return

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
    candidate_paths = [
        os.path.join(project_root, "tools", "Tesseract-OCR", "tesseract.exe"),
        os.path.join(project_root, "Tesseract-OCR", "tesseract.exe"),
    ]

    if platform.system().lower() == "windows":
        candidate_paths.extend(
            [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
                os.path.expandvars(
                    r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"
                ),
            ]
        )

    for candidate_path in candidate_paths:
        if candidate_path and os.path.exists(candidate_path):
            pytesseract.pytesseract.tesseract_cmd = candidate_path
            return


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
        "is_safe_for_auto_save": False,
        "warnings": reasons,
        "quality_reasons": reasons,
        "message": message,
    }


def missing_dependency_result() -> Dict | None:
    missing = list(OCR_IMPORT_ERRORS)

    if not missing:
        return None

    return build_unsafe_result(
        reason="OCR_DEPENDENCY_MISSING",
        message=(
            "Missing OCR Python package(s): "
            f"{', '.join(missing)}. Run: .\\venv\\Scripts\\python.exe -m pip install -r requirements.txt, "
            "then start with .\\venv\\Scripts\\python.exe -m streamlit run app.py"
        ),
    )


def load_env_value(name: str) -> str | None:
    value = os.getenv(name)
    if value:
        return value

    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return None

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, raw_value = stripped.split("=", 1)
        if key.strip() == name:
            return raw_value.strip().strip('"').strip("'")

    return None


def calculate_blur_score(image: Any) -> float:
    """Higher score means sharper image. Very low score means blurry."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def detect_glare_ratio(image: Any) -> float:
    """Detect localized overexposed patches without flagging a normal white UI."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]

    # Specular glare is usually very bright and low-saturation, but the key
    # safety signal is localization. A white/light background is broad, not a
    # compact patch, so it should not be treated as glare.
    bright_mask = ((value >= 248) & (saturation <= 45)).astype("uint8") * 255
    bright_ratio = float(np.count_nonzero(bright_mask) / bright_mask.size)

    if bright_ratio < 0.01 or bright_ratio > 0.70:
        return 0.0

    kernel = np.ones((9, 9), np.uint8)
    bright_mask = cv2.morphologyEx(bright_mask, cv2.MORPH_OPEN, kernel)
    contours, _ = cv2.findContours(
        bright_mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    total_pixels = bright_mask.size
    localized_glare_pixels = 0
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < 300:
            continue

        x, y, w, h = cv2.boundingRect(contour)
        extent = area / max(w * h, 1)
        patch_ratio = area / total_pixels

        if 0.005 <= patch_ratio <= 0.35 and extent >= 0.35:
            localized_glare_pixels += area

    return float(localized_glare_pixels / total_pixels)


def image_to_data_url(image_path: str) -> str:
    mime_type = mimetypes.guess_type(image_path)[0] or "image/png"
    image_bytes = Path(image_path).read_bytes()
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def parse_json_object(text: str) -> Dict:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if match:
        cleaned = match.group(0)

    return json.loads(cleaned)


def extract_text_with_openai_vision(image_path: str) -> Dict | None:
    api_key = load_env_value("OPENAI_API_KEY")
    if not api_key or requests is None:
        return None

    model = load_env_value("OPENAI_VISION_MODEL") or "gpt-4o-mini"
    prompt = (
        "Extract only the visible medical device display reading from this image. "
        "Return strict JSON only with keys text and confidence. "
        "The text should preserve labels such as SYS, DIA, PULSE, PR, SpO2, kg, C, mg/dL. "
        "If the reading is unclear, return a low confidence number. "
        "Example: {\"text\":\"SYS 120 DIA 80 PULSE 72\",\"confidence\":92}"
    )

    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": image_to_data_url(image_path)},
                    },
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": 120,
    }

    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=45,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    parsed = parse_json_object(content)
    text = str(parsed.get("text", "")).strip()
    confidence = float(parsed.get("confidence", 0))

    if not text:
        return None

    return {
        "text": text,
        "confidence": max(0.0, min(100.0, confidence)),
        "source": f"openai:{model}",
        "message": "Tesseract OCR used, so OpenAI Vision was used as fallback.",
    }


def classify_image_quality(
    extracted_text: str,
    confidence: float,
    blur_score: float,
    glare_ratio: float,
) -> tuple[str, list[str]]:
    warnings = []

    if blur_score < 80:
        warnings.append("BLURRY_IMAGE")

    if glare_ratio > 0.04:
        warnings.append("GLARE_DETECTED")

    if confidence < 60:
        warnings.append("LOW_OCR_CONFIDENCE")

    if not extracted_text:
        warnings.append("EMPTY_OCR_RESULT")
    elif not re.search(r"\d", extracted_text):
        warnings.append("INCOMPLETE_OCR_RESULT")

    return ("UNSAFE" if warnings else "OK"), warnings


def is_incomplete_ocr_text(extracted_text: str) -> bool:
    return not re.search(r"\d", extracted_text or "")


def openai_or_unsafe(
    image_path: str,
    reason: str,
    message: str,
    blur_score: float,
    glare_ratio: float,
) -> Dict:
    try:
        openai_result = extract_text_with_openai_vision(image_path)
    except Exception as exc:
        return build_unsafe_result(
            reason=reason,
            message=f"{message} OpenAI Vision fallback failed: {exc}",
            blur_score=blur_score,
            glare_ratio=glare_ratio,
            extra_reasons=["OPENAI_VISION_FAILED"],
        )

    if not openai_result:
        return build_unsafe_result(
            reason=reason,
            message=(
                f"{message} Set OPENAI_API_KEY for Vision fallback or install Tesseract OCR."
            ),
            blur_score=blur_score,
            glare_ratio=glare_ratio,
            extra_reasons=["OPENAI_API_KEY_MISSING"],
        )

    quality_status, quality_reasons = classify_image_quality(
        openai_result["text"],
        openai_result["confidence"],
        blur_score,
        glare_ratio,
    )
    return {
        "text": openai_result["text"],
        "confidence": round(openai_result["confidence"], 2),
        "blur_score": round(blur_score, 2),
        "glare_ratio": round(glare_ratio, 3),
        "quality_status": quality_status,
        "is_safe_for_auto_save": quality_status == "OK",
        "warnings": quality_reasons,
        "quality_reasons": quality_reasons,
        "source": openai_result["source"],
        "message": openai_result["message"],
    }


def preprocess_image(image_path: str) -> Tuple[Any, float, float]:
    dependency_result = missing_dependency_result()
    if dependency_result:
        raise RuntimeError(dependency_result["message"])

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
    dependency_result = missing_dependency_result()
    if dependency_result:
        return dependency_result

    processed, blur_score, glare_ratio = preprocess_image(image_path)

    # psm 6 assumes a block of text. Good starting point for display readings.
    config = "--psm 6 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz./:%°- "

    try:
        data = pytesseract.image_to_data(
            processed,
            output_type=pytesseract.Output.DICT,
            config=config,
        )
    except Exception as exc:
        if exc.__class__.__name__ == "TesseractNotFoundError":
            return openai_or_unsafe(
                image_path=image_path,
                reason="OCR_ENGINE_NOT_CONFIGURED",
                message=(
                    "Tesseract OCR is not installed or is not available in PATH. "
                    "Install Tesseract or set TESSERACT_CMD."
                ),
                blur_score=blur_score,
                glare_ratio=glare_ratio,
            )

        return openai_or_unsafe(
            image_path=image_path,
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

    if is_incomplete_ocr_text(extracted_text):
        return openai_or_unsafe(
            image_path=image_path,
            reason="INCOMPLETE_OCR_RESULT",
            message=f"Tesseract returned incomplete OCR text: {extracted_text or '<empty>'}.",
            blur_score=blur_score,
            glare_ratio=glare_ratio,
        )

    # These thresholds are practical defaults. Adjust after testing real sample images.
    quality_status, quality_reasons = classify_image_quality(
        extracted_text,
        avg_confidence,
        blur_score,
        glare_ratio,
    )

    return {
        "text": extracted_text,
        "confidence": round(avg_confidence, 2),
        "blur_score": round(blur_score, 2),
        "glare_ratio": round(glare_ratio, 3),
        "quality_status": quality_status,
        "is_safe_for_auto_save": quality_status == "OK",
        "warnings": quality_reasons,
        "quality_reasons": quality_reasons,
        "source": "tesseract",
    }
