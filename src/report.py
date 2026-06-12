from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

try:
    from fpdf import FPDF
except ModuleNotFoundError:
    FPDF = None


def clean_pdf_text(value: object) -> str:
    text = str(value or "")
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return " ".join(text.split())


def write_wrapped(pdf: FPDF, text: object, height: int = 6) -> None:
    pdf.set_x(pdf.l_margin)
    safe_text = clean_pdf_text(text)
    if not safe_text:
        safe_text = "-"
    pdf.multi_cell(0, height, safe_text)
    pdf.set_x(pdf.l_margin)


def generate_report(patient_id: str, device_type: str, observations: List[Dict]) -> Dict:
    summary = {
        "green": 0,
        "amber": 0,
        "red": 0,
    }

    for obs in observations:
        status = str(obs.get("status", "")).lower()
        if status in summary:
            summary[status] += 1

    return {
        "patientId": patient_id,
        "deviceType": device_type,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "observations": observations,
        "summary": summary,
    }


def generate_pdf_report(
    report_data: Dict,
    output_path: str,
    image_path: str | None = None,
    ocr_result: Dict | None = None,
) -> str:
    if FPDF is None:
        raise RuntimeError(
            "PDF report generation requires fpdf2. Run: pip install -r requirements.txt"
        )

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    ocr_result = ocr_result or {}
    quality_status = str(ocr_result.get("quality_status", "UNKNOWN")).upper()
    is_safe = bool(ocr_result.get("is_safe_for_auto_save", quality_status == "OK"))
    safety_note = (
        "SAFE FOR AUTO SAVE"
        if is_safe
        else "UNSAFE / MANUAL VERIFICATION REQUIRED"
    )

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Medical Device OCR Report", ln=True)

    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 7, f"Patient ID: {report_data.get('patientId', '')}", ln=True)
    pdf.cell(0, 7, f"Device Type: {report_data.get('deviceType', '')}", ln=True)
    pdf.cell(0, 7, f"Date: {report_data.get('generatedAt', '')}", ln=True)

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "OCR Quality", ln=True)
    pdf.set_font("Helvetica", size=10)
    write_wrapped(pdf, f"OCR Text: {ocr_result.get('text', '')}")
    pdf.cell(0, 7, f"Confidence: {ocr_result.get('confidence', 0)}%", ln=True)
    pdf.cell(0, 7, f"Blur Score: {ocr_result.get('blur_score', 0)}", ln=True)
    pdf.cell(0, 7, f"Glare Ratio: {ocr_result.get('glare_ratio', 0)}", ln=True)
    pdf.cell(0, 7, f"Quality Status: {quality_status}", ln=True)
    write_wrapped(pdf, f"Safety Note: {safety_note}")

    warnings = ocr_result.get("warnings") or ocr_result.get("quality_reasons") or []
    if warnings:
        write_wrapped(pdf, f"Warnings: {', '.join(map(str, warnings))}")

    if image_path:
        write_wrapped(pdf, f"Image Path: {image_path}")

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Observations", ln=True)
    pdf.set_font("Helvetica", size=10)
    observations = report_data.get("observations", [])
    if observations:
        for obs in observations:
            write_wrapped(
                pdf,
                f"{obs.get('parameter', '')}: {obs.get('value', '')} [{obs.get('status', '')}]",
            )
    else:
        write_wrapped(pdf, "No validated observations available.")

    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Summary", ln=True)
    pdf.set_font("Helvetica", size=10)
    summary = report_data.get("summary", {})
    pdf.cell(0, 7, f"Green: {summary.get('green', 0)}", ln=True)
    pdf.cell(0, 7, f"Amber: {summary.get('amber', 0)}", ln=True)
    pdf.cell(0, 7, f"Red: {summary.get('red', 0)}", ln=True)

    pdf.output(str(output))
    return str(output)
