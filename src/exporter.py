import json
from typing import Dict

try:
    from fpdf import FPDF
except ModuleNotFoundError:
    FPDF = None


def report_to_json_bytes(report: Dict) -> bytes:
    return json.dumps(report, indent=2).encode("utf-8")


def report_to_pdf_bytes(report: Dict) -> bytes:
    if FPDF is None:
        raise RuntimeError(
            "PDF export requires fpdf. Install dependencies with: pip install -r requirements.txt"
        )

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", "B", 16)
    pdf.cell(0, 10, "Medical Device OCR Report", ln=True)

    pdf.set_font("Arial", size=11)
    pdf.ln(4)
    pdf.cell(0, 8, f"Patient ID: {report.get('patientId', '')}", ln=True)
    pdf.cell(0, 8, f"Device Type: {report.get('deviceType', '')}", ln=True)
    pdf.cell(0, 8, f"Generated At: {report.get('generatedAt', '')}", ln=True)
    pdf.ln(4)

    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, "Observations", ln=True)
    pdf.set_font("Arial", size=11)

    for obs in report.get("observations", []):
        line = f"- {obs.get('parameter')}: {obs.get('value')} [{obs.get('status')}]"
        pdf.multi_cell(0, 8, line)

    pdf.ln(4)
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 8, "Summary", ln=True)
    pdf.set_font("Arial", size=11)
    summary = report.get("summary", {})
    pdf.cell(0, 8, f"Green: {summary.get('green', 0)}", ln=True)
    pdf.cell(0, 8, f"Amber: {summary.get('amber', 0)}", ln=True)
    pdf.cell(0, 8, f"Red: {summary.get('red', 0)}", ln=True)

    output = pdf.output(dest="S")
    if isinstance(output, str):
        return output.encode("latin-1")
    return bytes(output)
