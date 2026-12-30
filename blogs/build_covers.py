"""Draw each post's banner, blogs/<slug>/cover.png (1200x630).

Run from the repository root:

    uv run --with playwright python blogs/build_covers.py

Set CHROMIUM to a browser binary if Playwright has none installed. The cartoon
cast and colors come from seven-ways-trash-pickup-days/build_figures.py. No titles: the page shows them.
"""

# ruff: noqa: E501  (SVG markup)
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
# The seven-ways post owns the cast: colors, people, icons and arrows.
sys.path.insert(0, str(ROOT / "seven-ways-trash-pickup-days"))
from build_figures import (  # noqa: E402
    BG,
    BLUE,
    COPPER,
    GOLD,
    GREEN,
    INK,
    LINE,
    TEXT,
    flow,
    icon,
    person,
    rect,
    text,
)

# Scenes are drawn on a 400x210 field and scaled up, so they stay legible as thumbnails.


def panel(x, y, w, h, fill="white", dash=None):
    return rect(x, y, w, h, fill, "#bb8d45" if dash else INK, 12, 2, dash)


def platform(x, y, w, h):
    return panel(x, y, w, h, "#f7efdf", "6 7") + text(x + w / 2, y + 22, "UnitySVC", 15, COPPER, 700)


def line(x, y, w, color=LINE):
    return f'<path d="M{x} {y}h{w}" stroke="{color}" stroke-width="6" stroke-linecap="round"/>'


def stroke(d, color=INK, width=4):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>'


def lock(x, y):
    return stroke(f"M{x + 9} {y + 18}v-6a11 11 0 0 1 22 0v6") + rect(x, y + 18, 40, 30, GOLD, INK, 6) + stroke(f"M{x + 20} {y + 29}v8")


def bubble(x, y, w, fill, tail):
    return (
        rect(x, y, w, 44, fill, INK, 16)
        + f'<path d="M{tail} {y + 43}l-2 14l18 -14" fill="{fill}" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>'
    )


def overview():
    out = person(62, 50, GREEN) + platform(135, 35, 130, 140) + icon("box", 180, 78) + icon("coin", 182, 130)
    for y in (16, 112):
        out += f'<g transform="translate(345 {y}) scale(0.75) translate(-345 {-y})">{person(345, y, BLUE)}</g>'
    return out + flow("M106 108H127") + flow("M273 80L312 62") + flow("M273 130L312 154")


def register():
    out = person(105, 55, GREEN) + panel(215, 30, 105, 150) + rect(245, 20, 45, 20, GOLD, INK, 6)
    for y in (70, 100):
        out += line(235, y, 65)
    return out + f'<circle cx="267" cy="142" r="24" fill="{GREEN}" stroke="{INK}" stroke-width="2"/>' + stroke("M255 142l9 9l16 -18")


def list_a_product():
    out = person(62, 50, GREEN) + platform(135, 20, 240, 170)
    for i, name in enumerate(("box", "bell", "card")):
        x = 150 + i * 72
        out += rect(x, 60, 66, 100, "white", COPPER if i == 0 else LINE, 10, 4 if i == 0 else 2)
        out += icon(name, x + 12, 72) + line(x + 14, 130, 38) + line(x + 14, 145, 24)
    return out + flow("M102 108H142")


def gateway_service():
    out = panel(20, 25, 70, 62) + icon("houses", 31, 36) + panel(20, 123, 70, 62) + icon("cityhall", 31, 137)
    out += platform(145, 35, 110, 140) + lock(180, 90)
    out += person(335, 50, GREEN) + icon("truck", 344, 148)
    return out + flow("M96 56C125 56 118 90 137 92") + flow("M96 154C125 154 118 122 137 120") + flow("M262 105H298")


def customer_parameters():
    out = person(62, 50, BLUE) + panel(140, 30, 140, 150)
    for y, value in ((48, "78701"), (94, "Friday")):
        out += rect(158, y, 104, 32, BG, LINE, 8) + text(210, y + 22, value, 18, TEXT, 600)
    out += rect(175, 138, 70, 26, GOLD, INK, 8) + stroke("M200 151l7 6l13 -12", INK, 3)
    return out + person(345, 50, GREEN) + flow("M102 108H132") + flow("M288 108H308")


def secrets():
    out = person(65, 50, GREEN) + platform(145, 25, 120, 160) + lock(185, 70)
    out += rect(165, 138, 80, 28, "white", INK, 8) + text(205, 158, "••••••", 18, TEXT, 700)
    out += panel(305, 75, 75, 66, GREEN) + text(342, 115, "API", 19, TEXT, 700)
    return out + flow("M108 108H137") + flow("M272 108H297")


def hosted_app():
    out = person(62, 50, GREEN) + platform(135, 20, 130, 175)
    for y in (52, 98, 144):
        out += rect(157, y, 86, 40, "white", INK, 8) + icon("box", 182, y + 3, 0.8)
    out += person(345, 50, BLUE)
    return out + flow("M102 108H127") + flow("M273 108H307")


def consulting_room():
    out = rect(20, 12, 360, 186, "#f7efdf", "#bb8d45", 18, 2, "6 7")
    out += person(78, 75, BLUE) + person(322, 75, GREEN)
    out += bubble(100, 30, 100, "white", 115) + text(150, 60, "?", 26, TEXT, 700)
    out += bubble(200, 92, 90, GREEN, 265) + stroke("M231 114l10 9l18 -18")
    return out + lock(180, 145)


def bill_customers():
    out = person(62, 50, BLUE) + panel(145, 20, 110, 170)
    for y, w in ((48, 75), (72, 55), (96, 70)):
        out += line(163, y, w)
    out += stroke("M163 122h74", INK, 2) + icon("coin", 182, 138)
    out += person(345, 50, GREEN) + icon("wallet", 325, 172)
    return out + flow("M102 108H136", money=True) + flow("M264 108H308", money=True)


def app_that_charges():
    out = person(62, 50, BLUE) + platform(140, 25, 120, 120) + icon("bell", 171, 68, 1.4)
    out += person(345, 50, GREEN) + icon("coin", 182, 160)
    out += flow("M308 85H268") + flow("M132 85H102")
    return out + flow("M80 180H172", money=True) + flow("M228 180H320", money=True)


COVERS = {
    "sell-on-unitysvc": overview,
    "sell-register": register,
    "sell-list-a-product": list_a_product,
    "sell-gateway-service": gateway_service,
    "sell-customer-parameters": customer_parameters,
    "sell-secrets": secrets,
    "sell-hosted-app": hosted_app,
    "sell-consulting-room": consulting_room,
    "sell-bill-customers": bill_customers,
    "sell-app-that-charges": app_that_charges,
}


def svg(scene):
    markers = "".join(
        f'<marker id="{name}" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="6" markerHeight="6" orient="auto">'
        f'<path d="M2 2L10 6L2 10" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/></marker>'
        for name, color in (("service", INK), ("money", COPPER))
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 400 210">'
        f"<defs><style>text{{font-family:InterTight,Inter,Arial,sans-serif}}</style>{markers}</defs>"
        f'<rect width="400" height="210" fill="{BG}"/>{scene()}</svg>'
    )


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        page = browser.new_page(viewport={"width": 1200, "height": 630})
        for slug, scene in COVERS.items():
            page.set_content(f'<body style="margin:0">{svg(scene)}</body>')
            page.screenshot(path=ROOT / slug / "cover.png")
        browser.close()
    print(f"Wrote {len(COVERS)} covers")
