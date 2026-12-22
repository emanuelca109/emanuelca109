"""Genera el arte en código del perfil de GitHub (sin dependencias externas).

    python3 tools/code_art.py

Produce:
    assets/hero.svg       retrato hecho de tokens de código + presentación tipo terminal
    assets/coffee-3d.svg  taza de café 3D girando, renderizada con caracteres ASCII
    assets/stack.svg      tarjeta de tecnologías en un solo estilo

Misma idea que tulip_bouquet.py: cada celda de la rejilla es un carácter de un
token de código, y su color/densidad sale de la luz de la escena.
"""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHOTO = ROOT / "assets" / "foto-perfil.png"
FONT = "'Fira Code','JetBrains Mono',Consolas,'DejaVu Sans Mono','Courier New',monospace"
CHAR_W = 0.6  # ancho de un carácter monoespaciado, en em

BG_DARK, BG_MID = "#070a12", "#0c111c"
GREEN, CYAN, BLUE, GREY, WHITE = "#00FF66", "#00E5FF", "#58A6FF", "#8B949E", "#E6EDF3"


# ----------------------------------------------------------------- utilidades
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x


def smoothstep(lo: float, hi: float, x: float) -> float:
    t = clamp((x - lo) / (hi - lo))
    return t * t * (3 - 2 * t)


def hex_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(round(clamp(v, 0, 255))) for v in c)


def mix(a, b, t: float):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def ramp(stops: list[tuple[float, str]], t: float):
    t = clamp(t)
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            return mix(hex_rgb(c0), hex_rgb(c1), (t - t0) / (t1 - t0))
    return hex_rgb(stops[-1][1])


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def read_png(path: Path):
    """Decodificador PNG mínimo (8 bits, sin entrelazado)."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "no es PNG"
    pos, idat = 8, []
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and interlace == 0
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[ctype]
    raw, stride = zlib.decompress(b"".join(idat)), w * bpp
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        f, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        if f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b, c = prev[x], prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    if bpp == 1:
        rows = [bytearray(v for g in r for v in (g, g, g)) for r in rows]
    elif bpp in (2, 4):
        rows = [bytearray(v for k in range(0, len(r), bpp) for v in (r[k:k + 3] if bpp == 4 else (r[k],) * 3))
                for r in rows]
    return w, h, rows


def text_rows(grid: list[list[tuple[str, str] | None]], x0: float, y0: float, size: float, line: float,
              row_attr=lambda r: "") -> tuple[list[str], int]:
    """Convierte una rejilla de (carácter, clase) en filas <text> con tramos <tspan> por clase."""
    cw, out, letters = size * CHAR_W, [], 0
    for r, row in enumerate(grid):
        spans, c = [], 0
        while c < len(row):
            if row[c] is None:
                c += 1
                continue
            cls, start, chars = row[c][1], c, []
            while c < len(row) and row[c] is not None and row[c][1] == cls:
                chars.append(row[c][0])
                c += 1
            letters += len(chars)
            spans.append(f'<tspan x="{x0 + start * cw:.1f}" class="{cls}">{esc("".join(chars))}</tspan>')
        if spans:
            out.append(f'<text y="{y0 + r * line + size * 0.8:.1f}"{row_attr(r)}>{"".join(spans)}</text>')
    return out, letters


# ------------------------------------------------------------ retrato en código
PORTRAIT_TOKENS = (
    "/\\|/;:\\",                                      # sombras: pelo, camisa
    "//->=>::",                                        # medios tonos oscuros
    "fn(){}[]$x;",                                     # medios tonos
    "<?php$emanuel->build(new Idea);@Laravel::code#",  # luces: piel, brillos
)
PORTRAIT_RAMP = [(0.0, "#0b3a2a"), (0.30, "#0f7a4d"), (0.55, "#00d26a"), (0.78, "#7dffc0"), (1.0, "#f2fff8")]
LEVELS = 12


def portrait_grid(cols: int, rows: int, crop: tuple[int, int, int, int]):
    w, h, px = read_png(PHOTO)
    x0, y0, x1, y1 = crop
    cell_w, cell_h = (x1 - x0) / cols, (y1 - y0) / rows
    lum = [[0.0] * cols for _ in range(rows)]
    cover = [[0.0] * cols for _ in range(rows)]
    for r in range(rows):
        for c in range(cols):
            total = person = 0
            acc = 0.0
            ys = range(int(y0 + r * cell_h), min(h, int(y0 + (r + 1) * cell_h)), 2)
            xs = range(int(x0 + c * cell_w), min(w, int(x0 + (c + 1) * cell_w)), 2)
            for y in ys:
                line = px[y]
                for x in xs:
                    R, G, B = line[3 * x], line[3 * x + 1], line[3 * x + 2]
                    total += 1
                    if min(R, G, B) > 205 and max(R, G, B) - min(R, G, B) < 28:
                        continue  # fondo blanco del estudio
                    person += 1
                    acc += 0.30 * R + 0.59 * G + 0.11 * B
            cover[r][c] = person / max(total, 1)
            lum[r][c] = acc / max(person, 1) / 255.0
    # ecualización de histograma dentro de la silueta: la piel clara y el pelo
    # negro ocupan rangos estrechos, así se reparte todo el rango de luz
    inside = sorted(lum[r][c] for r in range(rows) for c in range(cols) if cover[r][c] >= 0.40)
    rank = lambda l: __import__("bisect").bisect_left(inside, l) / max(len(inside) - 1, 1)
    grid, count = [], 0
    for r in range(rows):
        row = []
        for c in range(cols):
            if cover[r][c] < 0.40:
                row.append(None)
                continue
            # borde: celdas de persona junto al fondo -> luz de contorno cian
            rim = any(0 <= r + dr < rows and 0 <= c + dc < cols and cover[r + dr][c + dc] < 0.40
                      for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            l = lum[r][c]
            gx = lum[r][min(c + 1, cols - 1)] - lum[r][max(c - 1, 0)]
            gy = lum[min(r + 1, rows - 1)][c] - lum[max(r - 1, 0)][c]
            edge = min(1.0, math.hypot(gx, gy) * 2.2)
            near = [lum[rr][cc] for rr in range(max(0, r - 2), min(rows, r + 3))
                    for cc in range(max(0, c - 2), min(cols, c + 3)) if cover[rr][cc] >= 0.40]
            detail = l - sum(near) / len(near)   # realce local: ojos, cejas, nariz, labios
            v = 0.65 * rank(l) + 0.35 * clamp((l - 0.04) / 0.86)
            light = clamp(0.26 + 0.74 * v + 2.4 * detail + 0.20 * edge * (1 - v))
            bucket = 0 if light < 0.34 else 1 if light < 0.50 else 2 if light < 0.70 else 3
            token = PORTRAIT_TOKENS[bucket]
            ch = token[(c + 3 * r) % len(token)]
            cls = "r" if rim else f"p{min(LEVELS - 1, int(light * LEVELS))}"
            row.append((ch, cls))
            count += 1
        grid.append(row)
    return grid, count


def build_hero() -> str:
    W, H = 880, 460
    size, line = 5.6, 5.9
    cols, rows = 92, 66
    px, py = 26, 50                       # esquina del retrato
    pw, ph = cols * size * CHAR_W, rows * line
    # recorte de la foto con la misma proporción que la rejilla
    crop_w = 760
    crop_h = crop_w * ph / pw
    crop = (44, 60, 44 + crop_w, int(60 + crop_h))
    grid, letters = portrait_grid(cols, rows, crop)
    delay = lambda r: f' style="animation-delay:{0.25 + r * 0.035:.2f}s"'
    lines, _ = text_rows(grid, px, py, size, line, delay)
    reveal = 0.25 + rows * 0.035

    palette = "\n".join(f".p{i}{{fill:{rgb_hex(ramp(PORTRAIT_RAMP, (i + 0.5) / LEVELS))}}}" for i in range(LEVELS))
    tx = px + pw + 34
    info = [
        ("Rol", "Desarrollador Full-Stack", WHITE),
        ("Backend", "PHP · Laravel · Python", WHITE),
        ("Datos", "MySQL · MongoDB", WHITE),
        ("Método", "programación asistida por IA", WHITE),
        ("Desde", "Colombia", WHITE),
    ]
    t0 = reveal * 0.45
    body = []
    for i, (k, v, color) in enumerate(info):
        y = 228 + i * 24
        d = t0 + 0.9 + i * 0.45
        body.append(
            f'<g class="type" style="animation-delay:{d:.2f}s"><text x="{tx}" y="{y}" class="mono kv">'
            f'<tspan fill="{GREEN}">▸ </tspan><tspan fill="{BLUE}">{esc(k.ljust(10))}:</tspan>'
            f'<tspan fill="{color}"> {esc(v)}</tspan></text></g>')
    done = t0 + 0.9 + len(info) * 0.45 + 0.2

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Enmanuel Cabrera — Full-Stack Developer. Retrato hecho con caracteres de código.">
<title>Enmanuel Cabrera — retrato hecho de código</title>
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="{BG_DARK}"/><stop offset=".5" stop-color="{BG_MID}"/><stop offset="1" stop-color="{BG_DARK}"/>
  </linearGradient>
  <linearGradient id="rule" x1="0" x2="1"><stop offset="0" stop-color="{GREEN}"/><stop offset=".5" stop-color="{CYAN}" stop-opacity=".7"/><stop offset="1" stop-color="{GREEN}" stop-opacity="0"/></linearGradient>
  <linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GREEN}" stop-opacity="0"/><stop offset=".85" stop-color="{GREEN}" stop-opacity=".22"/><stop offset="1" stop-color="#b6ffd9" stop-opacity=".9"/></linearGradient>
  <radialGradient id="halo" cx=".5" cy=".42" r=".55"><stop offset="0" stop-color="{GREEN}" stop-opacity=".10"/><stop offset="1" stop-color="{GREEN}" stop-opacity="0"/></radialGradient>
  <clipPath id="frame"><rect x="{px - 8}" y="{py - 8}" width="{pw + 16:.0f}" height="{ph + 16:.0f}" rx="12"/></clipPath>
</defs>
<style>
.mono{{font-family:{FONT}}}
.art text{{font-family:{FONT};font-size:{size}px;font-weight:700;opacity:0;animation:rv .7s ease-out forwards}}
{palette}
.r{{fill:{CYAN}}}
@keyframes rv{{0%{{opacity:0}}35%{{opacity:1;fill:#eafff4}}100%{{opacity:1}}}}
.scanbar{{animation:scan {reveal:.2f}s linear .25s forwards, scanloop 9s linear {reveal + 3:.2f}s infinite;opacity:0}}
@keyframes scan{{0%{{transform:translateY(0);opacity:1}}92%{{opacity:1}}100%{{transform:translateY({ph:.0f}px);opacity:0}}}}
@keyframes scanloop{{0%{{transform:translateY(0);opacity:0}}5%{{opacity:.6}}40%{{transform:translateY({ph:.0f}px);opacity:0}}100%{{transform:translateY({ph:.0f}px);opacity:0}}}}
.name{{font-size:30px;font-weight:800;fill:{GREEN};letter-spacing:1.5px;animation:pulse 3.5s ease-in-out infinite}}
@keyframes pulse{{0%,100%{{filter:drop-shadow(0 0 2px {GREEN})}}50%{{filter:drop-shadow(0 0 9px {GREEN}) drop-shadow(0 0 16px rgba(0,255,102,.35))}}}}
.sub{{font-size:13.5px;fill:{BLUE};font-weight:600}}
.kv{{font-size:12.5px;white-space:pre}}
.type{{opacity:0;animation:show .01s forwards}}
@keyframes show{{to{{opacity:1}}}}
.fade{{opacity:0;animation:fade .8s ease-out forwards}}
@keyframes fade{{to{{opacity:1}}}}
.cursor{{animation:blink 1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.dot{{animation:dot 2s ease-in-out infinite;transform-box:fill-box;transform-origin:center}}
@keyframes dot{{50%{{opacity:.4;transform:scale(.8)}}}}
@media (prefers-reduced-motion: reduce){{*{{animation-duration:.01s!important;animation-delay:0s!important;animation-iteration-count:1!important}}}}
</style>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="14" fill="url(#bg)" stroke="#30363D" stroke-width="1.5"/>
<circle cx="24" cy="22" r="5" fill="#FF5F56"/><circle cx="42" cy="22" r="5" fill="#FFBD2E"/><circle cx="60" cy="22" r="5" fill="#27C93F"/>
<text x="80" y="26" class="mono" font-size="12" fill="{GREY}">emanuel@github: ~/portrait — python3 render.py --chars=code</text>

<rect x="{px - 8}" y="{py - 8}" width="{pw + 16:.0f}" height="{ph + 16:.0f}" rx="12" fill="#05080d" stroke="#1f6f4a" stroke-opacity=".6"/>
<rect x="{px - 8}" y="{py - 8}" width="{pw + 16:.0f}" height="{ph + 16:.0f}" rx="12" fill="url(#halo)"/>
<g class="art">
{chr(10).join(lines)}
</g>
<g clip-path="url(#frame)"><rect class="scanbar" x="{px - 8}" y="{py - 40}" width="{pw + 16:.0f}" height="40" fill="url(#scan)"/></g>

<g class="mono">
  <g class="fade" style="animation-delay:{t0:.2f}s">
    <text x="{tx}" y="96" class="name">ENMANUEL CABRERA</text>
    <text x="{tx}" y="120" class="sub">// DESARROLLADOR FULL-STACK · IA &amp; DATOS</text>
    <rect x="{tx}" y="131" width="{W - tx - 30}" height="2" fill="url(#rule)"/>
  </g>
  <g class="fade" style="animation-delay:{t0 + 0.45:.2f}s">
    <text x="{tx}" y="166" font-size="13" font-weight="700" fill="{GREEN}">┌──(emanuelca109@github)-[~]</text>
    <text x="{tx}" y="186" font-size="13" font-weight="700" fill="{GREEN}">└─$ <tspan fill="{WHITE}">whoami</tspan></text>
  </g>
  {chr(10).join(body)}
  <g class="fade" style="animation-delay:{done:.2f}s">
    <text x="{tx}" y="{228 + len(info) * 24 + 10}" font-size="11.5" fill="{GREY}">✓ retrato renderizado con <tspan fill="{GREEN}">{letters:,}</tspan> caracteres de código</text>
    <rect x="{tx}" y="{H - 62}" width="196" height="24" rx="12" fill="#0D1117" stroke="#238636"/>
    <circle class="dot" cx="{tx + 14}" cy="{H - 50}" r="4.5" fill="{GREEN}"/>
    <text x="{tx + 26}" y="{H - 46}" font-size="10.5" font-weight="700" fill="{GREEN}">DISPONIBLE PARA PROYECTOS</text>
    <text x="{tx + 212}" y="{H - 46}" font-size="11.5" fill="{GREY}">estado: <tspan fill="{GREEN}" font-weight="700">en línea</tspan><tspan class="cursor" fill="{GREEN}"> █</tspan></text>
  </g>
</g>
</svg>
"""


# --------------------------------------------------------- taza de café en 3D
CUP_RAMP = " .,:;=+*#%@"
FRAMES = 40
SPIN_SECONDS = 8.0
LIGHT = (lambda v: tuple(x / math.sqrt(sum(y * y for y in v)) for x in v))((-0.55, 0.70, 0.55))

# material -> (clase css, color oscuro, color claro)
MATERIALS = {
    "cup": ("u", "#3b4a5a", "#f4f7fb"),
    "band": ("b", "#0a5c36", GREEN),
    "logo": ("l", "#0b4d66", CYAN),
    "coffee": ("k", "#2a1608", "#8a5a32"),
    "crema": ("m", "#6b4424", "#e6b98a"),
    "saucer": ("s", "#1c242e", "#8f9cab"),
}
SHADES = 6


def cup_points():
    """Puntos (posición, normal, material) de la taza, el plato y el café."""
    pts = []
    H, R0, R1 = 1.55, 0.72, 0.86

    def radius(y):
        return R0 + (R1 - R0) * (y / H) ** 0.8

    for i in range(170):
        a = math.tau * i / 170
        ca, sa = math.cos(a), math.sin(a)
        for j in range(56):
            y = H * j / 55
            r = radius(y)
            slope = (radius(min(H, y + 0.01)) - radius(max(0, y - 0.01))) / 0.02
            n = (ca, -slope, sa)
            ln = math.sqrt(1 + slope * slope)
            n = (n[0] / ln, n[1] / ln, n[2] / ln)
            mat = "cup"
            if 0.30 < y < 0.42 or 1.30 < y < 1.38:
                mat = "band"
            # logo </> en un lado: hace visible el giro
            da = (a - 0.0 + math.pi) % math.tau - math.pi
            if 0.55 < y < 1.15 and abs(da) < 0.55:
                u, v = da / 0.55, (y - 0.85) / 0.30
                if abs(abs(u) - 0.62 + 0.45 * abs(v)) < 0.16 or (abs(u) < 0.2 and abs(u + 0.55 * v) < 0.10):
                    mat = "logo"
            pts.append(((r * ca, y, r * sa), n, mat))
            pts.append(((r * 0.93 * ca, y, r * 0.93 * sa), (-ca, 0, -sa), "cup"))  # pared interior
    for i in range(130):  # café con crema en espiral
        a = math.tau * i / 130
        for j in range(18):
            rr = radius(1.38) * 0.92 * j / 17
            swirl = 0.5 + 0.5 * math.sin(3 * a + rr * 9)
            mat = "crema" if (rr > 0.55 or swirl > 0.82) else "coffee"
            pts.append(((rr * math.cos(a), 1.38, rr * math.sin(a)), (0, 1, 0), mat))
    for i in range(46):  # asa: medio toro en el lado +x
        t = -math.pi / 2 + math.pi * i / 45
        cx, cy = 0.82 + 0.36 * math.cos(t), 0.80 + 0.40 * math.sin(t)
        for k in range(18):
            p = math.tau * k / 18
            nx, ny, nz = math.cos(t) * math.cos(p), math.sin(t) * math.cos(p), math.sin(p)
            pts.append(((cx + 0.10 * nx, cy + 0.10 * ny, 0.10 * nz), (nx, ny, nz), "cup"))
    for i in range(200):  # plato
        a = math.tau * i / 200
        ca, sa = math.cos(a), math.sin(a)
        for j in range(26):
            rr = 1.30 * j / 25
            y = -0.06 + 0.12 * smoothstep(0.85, 1.30, rr)
            slope = 0.12 * (smoothstep(0.85, 1.30, rr + 0.01) - smoothstep(0.85, 1.30, rr - 0.01)) / 0.02
            ln = math.sqrt(1 + slope * slope)
            pts.append(((rr * ca, y, rr * sa), (-slope * ca / ln, 1 / ln, -slope * sa / ln), "saucer"))
    return pts


def render_cup(points, angle: float, cols: int, rows: int, aspect: float, phase: float):
    tilt = math.radians(24)
    ct, st, cy_, sy_ = math.cos(tilt), math.sin(tilt), math.cos(angle), math.sin(angle)
    scale = cols / 3.6
    zbuf = [[-1e9] * cols for _ in range(rows)]
    cell = [[None] * cols for _ in range(rows)]

    def rot(v):
        x, y, z = v
        x, z = x * cy_ + z * sy_, -x * sy_ + z * cy_   # giro en Y
        y, z = y * ct - z * st, y * st + z * ct        # cámara inclinada hacia abajo
        return x, y, z

    for p, n, mat in points:
        x, y, z = rot(p)
        nx, ny, nz = rot(n)
        if nz < -0.05 and mat != "cup":
            continue
        c = int(cols / 2 + x * scale)
        r = int(rows * 0.58 - (y - 0.55) * scale * aspect)
        if not (0 <= r < rows and 0 <= c < cols) or z <= zbuf[r][c]:
            continue
        if nz < 0:
            nx, ny, nz = -nx, -ny, -nz
        diff = max(0.0, nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2])
        hx, hy, hz = LIGHT[0], LIGHT[1], LIGHT[2] + 1
        hl = math.sqrt(hx * hx + hy * hy + hz * hz)
        spec = max(0.0, (nx * hx + ny * hy + nz * hz) / hl) ** 24
        light = clamp(0.26 + 0.92 * diff + 0.55 * spec)
        zbuf[r][c] = z
        cell[r][c] = (light, mat)

    grid = []
    for r in range(rows):
        row = []
        for c in range(cols):
            if cell[r][c] is None:
                row.append(None)
                continue
            light, mat = cell[r][c]
            ch = CUP_RAMP[max(1, min(len(CUP_RAMP) - 1, int(light * len(CUP_RAMP))))]
            row.append((ch, f"{MATERIALS[mat][0]}{min(SHADES - 1, int(light * SHADES))}"))
        grid.append(row)
    # vapor: tres hilos que suben y se mecen
    for k in range(3):
        for j in range(26):
            h = j / 25
            rise = (h + phase) % 1.0
            x = (k - 1) * 0.32 + 0.12 * math.sin(rise * 7 + k * 2.1 + phase * math.tau) * (0.4 + rise)
            y = 1.75 + rise * 1.25
            px, py, _ = rot((x, y, 0.0))
            c = int(cols / 2 + px * scale)
            r = int(rows * 0.58 - (py - 0.55) * scale * aspect)
            if 0 <= r < rows and 0 <= c < cols and grid[r][c] is None and rise < 0.92:
                ch = "(" if math.cos(rise * 7 + k * 2.1 + phase * math.tau) > 0 else ")"
                ch = "~" if rise > 0.55 else "'" if rise < 0.12 else ch
                grid[r][c] = (ch, f"v{min(3, int((1 - rise) * 4))}")
    return grid


def build_coffee() -> str:
    W, H = 880, 300
    size, line = 7.0, 7.6
    cols, rows = 78, 35
    x0, y0 = 22, 22
    aspect = (size * CHAR_W) / line
    pts = cup_points()
    frames = []
    for f in range(FRAMES):
        grid = render_cup(pts, math.tau * f / FRAMES, cols, rows, aspect, f / FRAMES)
        lines, _ = text_rows(grid, x0, y0, size, line)
        delay = f * SPIN_SECONDS / FRAMES - SPIN_SECONDS
        frames.append(f'<g class="f" style="animation-delay:{delay:.3f}s">{"".join(lines)}</g>')
    shades = []
    for cls, dark, bright in MATERIALS.values():
        for i in range(SHADES):
            t = (i + 0.5) / SHADES
            shades.append(f".{cls}{i}{{fill:{rgb_hex(mix(hex_rgb(dark), hex_rgb(bright), t))}}}")
    steam = "".join(f".v{i}{{fill:#c9d1d9;fill-opacity:{0.18 + 0.2 * i:.2f}}}" for i in range(4))
    slot = 100 / FRAMES
    tx = x0 + cols * size * CHAR_W + 40
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Taza de café en 3D girando, hecha con caracteres ASCII">
<title>Coffee.Dat — taza 3D renderizada con caracteres</title>
<defs>
  <linearGradient id="cbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG_DARK}"/><stop offset=".5" stop-color="#0e1524"/><stop offset="1" stop-color="{BG_DARK}"/></linearGradient>
  <radialGradient id="glow" cx=".5" cy=".62" r=".5"><stop offset="0" stop-color="#e6b98a" stop-opacity=".10"/><stop offset="1" stop-color="#e6b98a" stop-opacity="0"/></radialGradient>
</defs>
<style>
.mono{{font-family:{FONT}}}
.f{{opacity:0;animation:fr {SPIN_SECONDS}s step-end infinite}}
.f text{{font-family:{FONT};font-size:{size}px;font-weight:700}}
@keyframes fr{{0%{{opacity:1}}{slot:.3f}%{{opacity:0}}100%{{opacity:0}}}}
{chr(10).join(shades)}
{steam}
.cursor{{animation:blink 1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
@media (prefers-reduced-motion: reduce){{.f{{animation:none}}.f:first-of-type{{opacity:1}}}}
</style>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="14" fill="url(#cbg)" stroke="#30363D" stroke-width="1.5"/>
<rect x="{x0 - 6}" y="{y0 - 6}" width="{cols * size * CHAR_W + 12:.0f}" height="{rows * line + 12:.0f}" rx="12" fill="url(#glow)"/>
{chr(10).join(frames)}
<g class="mono">
  <text x="{tx}" y="62" font-size="12" fill="{GREY}">// proyecto insignia</text>
  <text x="{tx}" y="96" font-size="28" font-weight="800" fill="#e6b98a">☕ Coffee.Dat</text>
  <text x="{tx}" y="122" font-size="13" font-weight="600" fill="{BLUE}">E-commerce para la caficultura colombiana</text>
  <rect x="{tx}" y="134" width="{W - tx - 34}" height="2" fill="#e6b98a" fill-opacity=".45"/>
  <text x="{tx}" y="164" font-size="12.5" fill="{WHITE}"><tspan fill="{GREEN}">▸ </tspan>Catálogo de insumos, maquinaria y café</text>
  <text x="{tx}" y="186" font-size="12.5" fill="{WHITE}"><tspan fill="{GREEN}">▸ </tspan>Carrito, autenticación y panel admin</text>
  <text x="{tx}" y="208" font-size="12.5" fill="{WHITE}"><tspan fill="{GREEN}">▸ </tspan>Laravel · PHP · Tailwind · MySQL</text>
  <text x="{tx}" y="252" font-size="11.5" fill="{GREY}">$ render --frames={FRAMES} --chars="{esc(CUP_RAMP.strip())}"<tspan class="cursor" fill="{GREEN}"> █</tspan></text>
</g>
</svg>
"""


# ------------------------------------------------------------- tarjeta de stack
STACK = (
    ("backend", ("PHP", "Laravel", "Python", "Node.js")),
    ("frontend", ("JavaScript", "Tailwind CSS", "Bootstrap", "HTML · CSS")),
    ("datos", ("MySQL", "MongoDB", "PostgreSQL")),
    ("ia", ("Programación asistida por IA", "Automatización")),
    ("entorno", ("Git", "GitHub", "Linux", "VS Code", "Postman")),
)


def build_stack() -> str:
    W, row_h, top = 880, 42, 66
    H = top + len(STACK) * row_h + 16
    rows = []
    for i, (label, items) in enumerate(STACK):
        y = top + i * row_h
        x = 170
        chips = []
        for j, item in enumerate(items):
            w = len(item) * 7.4 + 26
            chips.append(f'<rect x="{x:.0f}" y="{y - 17}" width="{w:.0f}" height="26" rx="13" fill="#0f1f17" stroke="#1f6f4a"/>'
                         f'<text x="{x + w / 2:.0f}" y="{y}" text-anchor="middle" font-size="12.5" fill="{WHITE}">{esc(item)}</text>')
            x += w + 10
        rows.append(f'<g class="row" style="animation-delay:{0.15 + i * 0.12:.2f}s">'
                    f'<text x="40" y="{y}" font-size="12.5" fill="{GREEN}">▸ <tspan fill="{GREY}">{label}</tspan></text>'
                    f'{"".join(chips)}</g>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Tecnologías: {esc(', '.join(i for _, its in STACK for i in its))}">
<title>Stack tecnológico</title>
<defs><linearGradient id="sbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG_DARK}"/><stop offset=".5" stop-color="{BG_MID}"/><stop offset="1" stop-color="{BG_DARK}"/></linearGradient></defs>
<style>
text{{font-family:{FONT}}}
.row{{opacity:0;animation:in .6s ease-out forwards}}
@keyframes in{{from{{opacity:0;transform:translateX(-8px)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion: reduce){{.row{{animation:none;opacity:1}}}}
</style>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="14" fill="url(#sbg)" stroke="#30363D" stroke-width="1.5"/>
<text x="40" y="34" font-size="12" fill="{GREY}">~/stack <tspan fill="{GREEN}">$</tspan> ls --herramientas</text>
{chr(10).join(rows)}
</svg>
"""


def main() -> None:
    out = ROOT / "assets"
    for name, build in (("hero.svg", build_hero), ("coffee-3d.svg", build_coffee), ("stack.svg", build_stack)):
        svg = build()
        (out / name).write_text(svg, encoding="utf-8")
        print(f"{name}: {len(svg.encode()) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
