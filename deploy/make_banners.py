"""Draws assets/banner_light.png and assets/banner_dark.png from deploy/brand.json, so a rename is one edit here and one run."""
import json, os
from PIL import Image, ImageDraw, ImageFont
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = json.load(open(os.path.join(R, "deploy/brand.json"), encoding="utf-8"))
F = lambda w, s: ImageFont.truetype(os.path.join(R, "deploy/fonts", f"Montserrat-{w}.ttf"), s)
for mode, logo, ink, sub in [("light", "logo.png", (30, 33, 48), (71, 85, 105)), ("dark", "logo-dark.png", (236, 240, 246), (148, 163, 184))]:
    W, H = 1800, 360
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    lg = Image.open(os.path.join(R, "web/public", logo)).convert("RGBA"); lg.thumbnail((270, 270), Image.LANCZOS)
    big, small = F("Medium", 150), F("Regular", 46)
    lines = B["subtitle_lines"]; tw = max([d.textlength(B["name"], font=big)] + [d.textlength(l, font=small) for l in lines])
    x0 = int((W - (lg.width + 60 + tw)) / 2); im.alpha_composite(lg, (x0, (H - lg.height) // 2))
    tx = x0 + lg.width + 60; d.text((tx, 30), B["name"], font=big, fill=ink)
    for i, l in enumerate(lines): d.text((tx + 4, 210 + i * 60), l, font=small, fill=sub)
    im.save(os.path.join(R, "assets", f"banner_{mode}.png"))
print("ok")
# the social card of the project page (1200x630)
og = Image.new("RGB", (1200, 630), "white"); b = Image.open(os.path.join(R, "assets/banner_light.png")).convert("RGBA"); b.thumbnail((1120, 400), Image.LANCZOS)
og.paste(b, ((1200 - b.width) // 2, (630 - b.height) // 2), b); og.save(os.path.join(R, "docs/assets/og.jpg"), quality=90)
