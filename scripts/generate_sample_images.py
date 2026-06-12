"""
Generate simple sample digital-display-like images for local testing.
Run:
    python scripts/generate_sample_images.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

SAMPLES_DIR = Path("samples")
SAMPLES_DIR.mkdir(exist_ok=True)


def create_display(filename: str, lines: list[str], blur: bool = False, glare: bool = False):
    img = Image.new("RGB", (640, 360), color=(15, 20, 25))
    draw = ImageDraw.Draw(img)

    try:
        font_big = ImageFont.truetype("arial.ttf", 82)
        font_small = ImageFont.truetype("arial.ttf", 42)
    except Exception:
        font_big = ImageFont.load_default()
        font_small = ImageFont.load_default()

    y = 60
    for idx, line in enumerate(lines):
        font = font_big if idx == 0 else font_small
        draw.text((70, y), line, fill=(220, 255, 220), font=font)
        y += 95

    if glare:
        draw.ellipse((350, 20, 620, 230), fill=(255, 255, 255))
        draw.ellipse((380, 45, 590, 200), fill=(240, 240, 240))

    if blur:
        img = img.filter(ImageFilter.GaussianBlur(radius=5))

    img.save(SAMPLES_DIR / filename)


create_display("bp_monitor_good.png", ["120 / 80", "Pulse 72"])
create_display("oximeter_good.png", ["SpO2 98", "PR 76"])
create_display("weight_scale_good.png", ["68.5 kg"])
create_display("glucometer_good.png", ["126 mg/dL"])
create_display("thermometer_good.png", ["37.2 C"])
create_display("bp_monitor_blurry.png", ["120 / 80", "Pulse 72"], blur=True)
create_display("bp_monitor_glare.png", ["120 / 80", "Pulse 72"], glare=True)

print("Sample images generated in samples/ folder.")
