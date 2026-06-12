from typing import Dict, List, Tuple, Union

Number = Union[int, float]


def classify_bp(systolic: int, diastolic: int) -> str:
    if systolic < 90 or diastolic < 60:
        return "AMBER"
    if systolic <= 120 and diastolic <= 80:
        return "GREEN"
    if systolic <= 139 and diastolic <= 89:
        return "AMBER"
    return "RED"


def classify_pulse(pulse: int) -> str:
    if 60 <= pulse <= 100:
        return "GREEN"
    if 50 <= pulse <= 120:
        return "AMBER"
    return "RED"


def classify_spo2(spo2: int) -> str:
    if spo2 >= 95:
        return "GREEN"
    if 90 <= spo2 < 95:
        return "AMBER"
    return "RED"


def classify_glucose(glucose: int) -> str:
    if 70 <= glucose <= 140:
        return "GREEN"
    if 141 <= glucose <= 199:
        return "AMBER"
    return "RED"


def classify_temperature(temp: float) -> str:
    # Celsius assumption.
    if 36.1 <= temp <= 37.2:
        return "GREEN"
    if 35.0 <= temp < 36.1 or 37.3 <= temp <= 38.0:
        return "AMBER"
    return "RED"


def classify_weight(weight: float) -> str:
    # Weight alone is not enough to classify without height, age, BMI, etc.
    return "GREEN"


def plausibility_check(reading: Dict[str, Number]) -> Tuple[bool, List[str]]:
    """Reject medically impossible or highly unlikely values before saving."""
    errors: List[str] = []

    if "systolic" in reading and not (50 <= int(reading["systolic"]) <= 260):
        errors.append("Systolic value outside plausible range")

    if "diastolic" in reading and not (30 <= int(reading["diastolic"]) <= 180):
        errors.append("Diastolic value outside plausible range")

    if "pulse" in reading and not (30 <= int(reading["pulse"]) <= 220):
        errors.append("Pulse value outside plausible range")

    if "spo2" in reading and not (50 <= int(reading["spo2"]) <= 100):
        errors.append("SpO2 value outside plausible range")

    if "glucose" in reading and not (20 <= int(reading["glucose"]) <= 600):
        errors.append("Glucose value outside plausible range")

    if "temperature" in reading and not (30.0 <= float(reading["temperature"]) <= 45.0):
        errors.append("Temperature value outside plausible Celsius range")

    if "weight" in reading and not (2.0 <= float(reading["weight"]) <= 350.0):
        errors.append("Weight value outside plausible range")

    return len(errors) == 0, errors


def validate_reading(device_type: str, reading: Dict[str, Number]) -> List[Dict]:
    observations: List[Dict] = []

    if "systolic" in reading and "diastolic" in reading:
        observations.append({
            "parameter": "Blood Pressure",
            "value": f"{int(reading['systolic'])}/{int(reading['diastolic'])}",
            "status": classify_bp(int(reading["systolic"]), int(reading["diastolic"])),
        })

    if "pulse" in reading:
        observations.append({
            "parameter": "Pulse",
            "value": int(reading["pulse"]),
            "status": classify_pulse(int(reading["pulse"])),
        })

    if "spo2" in reading:
        observations.append({
            "parameter": "SpO2",
            "value": int(reading["spo2"]),
            "status": classify_spo2(int(reading["spo2"])),
        })

    if "glucose" in reading:
        observations.append({
            "parameter": "Glucose",
            "value": int(reading["glucose"]),
            "status": classify_glucose(int(reading["glucose"])),
        })

    if "temperature" in reading:
        observations.append({
            "parameter": "Temperature",
            "value": float(reading["temperature"]),
            "status": classify_temperature(float(reading["temperature"])),
        })

    if "weight" in reading:
        observations.append({
            "parameter": "Weight",
            "value": float(reading["weight"]),
            "status": classify_weight(float(reading["weight"])),
        })

    return observations
