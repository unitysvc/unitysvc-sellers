"""Draw each post's banner, blogs/<slug>/cover.png (1200x630).

Run from the repository root:

    uv run --with playwright python blogs/build_covers.py

Set CHROMIUM to a browser binary if Playwright has none installed. The cartoon
cast and colors follow the trash pickup tutorial. No titles: the page shows them.
"""

# ruff: noqa: E501  (SVG path data)
import os
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent

INK, TEXT, MUTED, COPPER = "#353044", "#1f1d17", "#55514a", "#855000"
LINE, BG, BLUE, GREEN, GOLD = "#d9d3c0", "#faf9f5", "#aac0fe", "#b7dfce", "#ffb547"
SKIN = "#ffdbb6"


def text(x, y, value, size=18, color=TEXT, weight=400, anchor="middle"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{escape(value)}</text>'
    )


def rect(x, y, w, h, fill="white", stroke=INK, radius=14, sw=2, dash=None):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{sw}"{extra}/>'
    )


def person(cx, top, shirt):
    """A figure about 75 wide and 115 tall."""
    art = (
        f'<path d="M150 189V218H177V189" fill="{SKIN}"/>'
        f'<path d="M124 137C124 112 146 100 168 102C194 102 208 121 208 144L220 157Q225 163 212 167C208 190 191 202 167 201C140 200 121 182 121 156Z" fill="{SKIN}"/>'
        f'<path d="M121 143C114 116 135 98 163 100C192 97 211 119 207 143C193 139 183 129 179 118C166 138 148 141 121 143Z" fill="{INK}"/>'
        f'<circle cx="169" cy="153" r="4" fill="{INK}"/><circle cx="197" cy="151" r="3.5" fill="{INK}"/>'
        '<path d="M181 178Q194 184 205 174" fill="none"/>'
        f'<path d="M109 235C117 214 136 207 151 207Q164 220 178 207C201 210 215 221 220 238L211 334H116Z" fill="{shirt}"/>'
        f'<path d="M109 235C91 253 88 280 98 303Q104 314 118 307L119 287C107 283 111 260 121 252M216 237C234 258 230 285 243 307L269 315C281 321 275 340 264 338L232 327C217 315 207 281 205 259" fill="{SKIN}"/>'
        '<path d="M116 334H211L207 399H177L164 355L151 399H121Z" fill="#77748f"/>'
        f'<path d="M120 395H152V412H106C105 402 113 401 120 395ZM177 395H207C216 402 223 401 223 412H177Z" fill="{INK}"/>'
    )
    return (
        f'<g transform="translate({cx - 60} {top - 36}) scale(0.36)" stroke="{INK}" '
        f'stroke-width="6" stroke-linecap="round" stroke-linejoin="round">{art}</g>'
    )


def icon(name, x, y, scale=1.0):
    shapes = {
        "truck": f'<path d="M2 6H30V30H2Z" fill="{GREEN}"/><path d="M30 14H40L48 22V30H30Z" fill="white"/><circle cx="12" cy="31" r="5" fill="white"/><circle cx="38" cy="31" r="5" fill="white"/><path d="M10 13L16 24L22 13" fill="none"/>',
        "houses": f'<path d="M2 20L13 9L24 20V34H2Z" fill="white"/><path d="M24 16L35 5L46 16V34H24Z" fill="{SKIN}"/><path d="M9 34V26H17V34M31 34V24H39V34"/>',
        "cityhall": '<path d="M2 14L24 2L46 14Z" fill="#ebe7d8"/><path d="M6 14H42V34H6Z" fill="white"/><path d="M13 18V30M21 18V30M28 18V30M35 18V30M2 34H46"/>',
        "bell": f'<path d="M8 28Q12 24 12 16Q13 6 22 6Q31 6 32 16Q32 24 36 28Z" fill="{GOLD}"/><path d="M18 32Q22 37 26 32M22 6V2"/>',
        "coin": f'<circle cx="18" cy="18" r="16" fill="{GOLD}"/><path d="M23 11H17Q10 15 18 18Q27 22 15 25M18 7V29" fill="none"/>',
        "wallet": f'<rect x="2" y="5" width="34" height="26" rx="6" fill="{GOLD}"/><path d="M25 14H38V25H25Z" fill="#ffe0ae"/>',
        "card": '<rect x="2" y="6" width="40" height="28" rx="5" fill="white"/><path d="M2 14H42M8 26H18"/>',
        "box": '<path d="M3 12L20 3L37 12V31L20 40L3 31Z" fill="#d5def5"/><path d="M3 12L20 21L37 12M20 21V40"/>',
    }
    return (
        f'<g transform="translate({x} {y}) scale({scale})" fill="none" stroke="{INK}" '
        f'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">{shapes[name]}</g>'
    )


def flow(d, money=False, dashed=False):
    color, marker = (COPPER, "money") if money else (INK, "service")
    extra = ' stroke-dasharray="6 7"' if dashed else ""
    return (
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.8" '
        f'stroke-linecap="round" stroke-linejoin="round" marker-end="url(#{marker})"{extra}/>'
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
