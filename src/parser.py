import re
from typing import Dict, List, Union

Number = Union[int, float]


def extract_numbers(text: str) -> List[Number]:
    """Extract integer and decimal numbers from OCR text."""
    values = []
    for token in re.findall(r"\d+(?:\.\d+)?", text or ""):
        if "." in token:
            values.append(float(token))
        else:
            values.append(int(token))
    return values


def parse_bp_monitor(text: str) -> Dict[str, Number]:
    raw_text = text or ""
    lowered = raw_text.lower()
    numbers = extract_numbers(raw_text)
    result: Dict[str, Number] = {}

    sys_match = re.search(r"(?:sys|systolic)\D*(\d{2,3})", lowered)
    dia_match = re.search(r"(?:dia|diastolic)\D*(\d{2,3})", lowered)
    pulse_match = re.search(r"(?:pulse|pr|bpm)\D*(\d{2,3})", lowered)
    slash_match = re.search(r"(\d{2,3})\s*/\s*(\d{2,3})", lowered)

    if sys_match:
        result["systolic"] = int(sys_match.group(1))
    if dia_match:
        result["diastolic"] = int(dia_match.group(1))
    if pulse_match:
        result["pulse"] = int(pulse_match.group(1))

    if slash_match:
        result.setdefault("systolic", int(slash_match.group(1)))
        result.setdefault("diastolic", int(slash_match.group(2)))

    if ("systolic" not in result or "diastolic" not in result) and len(numbers) >= 2:
        result.setdefault("systolic", int(numbers[0]))
        result.setdefault("diastolic", int(numbers[1]))

    if "pulse" not in result and len(numbers) >= 3:
        result["pulse"] = int(numbers[2])

    return result


def parse_pulse_oximeter(text: str) -> Dict[str, Number]:
    numbers = [int(float(n)) for n in extract_numbers(text)]
    lowered = (text or "").lower()
    result: Dict[str, Number] = {}

    # If OCR contains labels, use them. Otherwise use plausible ranges.
    spo2_match = re.search(r"(?:spo2|sp02|oxygen|o2)\D*(\d{2,3})", lowered)
    pulse_match = re.search(r"(?:pulse|pr|bpm)\D*(\d{2,3})", lowered)

    if spo2_match:
        result["spo2"] = int(spo2_match.group(1))
    if pulse_match:
        result["pulse"] = int(pulse_match.group(1))

    if not result and numbers:
        # Typical oximeter screen has SpO2 around 70-100 and pulse around 30-220.
        for num in numbers:
            if "spo2" not in result and 70 <= num <= 100:
                result["spo2"] = num
            elif "pulse" not in result and 30 <= num <= 220:
                result["pulse"] = num

    return result


def parse_weight_scale(text: str) -> Dict[str, Number]:
    numbers = extract_numbers(text)
    if numbers:
        return {"weight": float(numbers[0])}
    return {}


def parse_temperature(text: str) -> Dict[str, Number]:
    numbers = extract_numbers(text)
    if numbers:
        return {"temperature": float(numbers[0])}
    return {}


def parse_glucometer(text: str) -> Dict[str, Number]:
    numbers = extract_numbers(text)
    if numbers:
        return {"glucose": int(numbers[0])}
    return {}


def parse_device_reading(device_type: str, text: str) -> Dict[str, Number]:
    device_type = (device_type or "").lower().strip()

    if device_type == "blood pressure monitor":
        return parse_bp_monitor(text)

    if device_type == "pulse oximeter":
        return parse_pulse_oximeter(text)

    if device_type == "weight scale":
        return parse_weight_scale(text)

    if device_type == "thermometer":
        return parse_temperature(text)

    if device_type == "glucometer":
        return parse_glucometer(text)

    return {}
