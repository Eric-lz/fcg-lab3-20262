"""
Visualização: Geografia do Risco no Trânsito de Porto Alegre (2021–2026)
Mapa de hexágonos sobreposto ao contorno oficial do município (IBGE),
contrastando densidade de acidentes e proporção de ocorrências graves/fatais.

Python puro (apenas biblioteca padrão) — gera saída vetorial em SVG.
"""

from __future__ import annotations

import csv
import json
import math
import os
from collections import defaultdict
from xml.sax.saxutils import escape


# ---------------------------------------------------------------------------
# Utilitários de formatação e cores
# ---------------------------------------------------------------------------

def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def fmt_pt(val: float, decimals: int = 2) -> str:
    return f"{val:.{decimals}f}".replace(".", ",")


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def interp_palette(t: float, stops: list[tuple[float, str]]) -> str:
    """Interpolação linear em RGB sobre uma lista de (posição [0..1], cor hex)."""
    t = max(0.0, min(1.0, t))
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t0 <= t <= t1:
            u = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            r0, g0, b0 = hex_to_rgb(c0)
            r1, g1, b1 = hex_to_rgb(c1)
            return rgb_to_hex((
                round(r0 + (r1 - r0) * u),
                round(g0 + (g1 - g0) * u),
                round(b0 + (b1 - b0) * u),
            ))
    return stops[-1][1]


# Paleta A (Volume - escala azul sequencial)
PALETTE_VOL = [
    (0.00, "#EFF6FF"),
    (0.25, "#BFDBFE"),
    (0.50, "#60A5FA"),
    (0.75, "#2563EB"),
    (0.92, "#1E3A8A"),
    (1.00, "#0F172A"),
]

# Paleta B (Gravidade - escala quente âmbar -> vermelho -> vinho)
PALETTE_SEV = [
    (0.00, "#FEF9C3"),
    (0.25, "#FCD34D"),
    (0.50, "#F97316"),
    (0.75, "#DC2626"),
    (0.92, "#991B1B"),
    (1.00, "#4C0519"),
]


# ---------------------------------------------------------------------------
# Projeção local em km e grade hexagonal (pointy-top)
# ---------------------------------------------------------------------------

LAT0 = -30.08
LON0 = -51.18
KM_PER_DEG_LAT = 111.32
KM_PER_DEG_LON = 111.32 * math.cos(math.radians(LAT0))


def lonlat_to_km(lon: float, lat: float) -> tuple[float, float]:
    return (lon - LON0) * KM_PER_DEG_LON, (lat - LAT0) * KM_PER_DEG_LAT


def km_to_hex(x: float, y: float, size_km: float) -> tuple[int, int]:
    """Converte coordenadas em km para índices axiais (q, r) de hexágono pointy-top."""
    q = (math.sqrt(3.0) / 3.0 * x - 1.0 / 3.0 * y) / size_km
    r = (2.0 / 3.0 * y) / size_km
    s = -q - r
    rq, rr, rs = round(q), round(r), round(s)
    dq, dr, ds = abs(rq - q), abs(rr - r), abs(rs - s)
    if dq > dr and dq > ds:
        rq = -rr - rs
    elif dr > ds:
        rr = -rq - rs
    return rq, rr


def hex_center_km(q: int, r: int, size_km: float) -> tuple[float, float]:
    x = size_km * math.sqrt(3.0) * (q + r / 2.0)
    y = size_km * 1.5 * r
    return x, y


def hex_vertices_km(q: int, r: int, size_km: float) -> list[tuple[float, float]]:
    cx, cy = hex_center_km(q, r, size_km)
    pts = []
    for i in range(6):
        ang = math.radians(60 * i - 30)
        pts.append((cx + size_km * math.cos(ang), cy + size_km * math.sin(ang)))
    return pts


# ---------------------------------------------------------------------------
# Leitura dos dados
# ---------------------------------------------------------------------------

def resolve_root() -> str:
    if os.path.exists("dataset/cat_acidentes.csv"):
        return "."
    if os.path.exists("../dataset/cat_acidentes.csv"):
        return ".."
    raise FileNotFoundError("Diretório dataset/ não encontrado.")


def load_poa_polygons(geojson_path: str) -> list[list[tuple[float, float]]]:
    """Retorna lista de anéis externos em km (x, y) a partir do GeoJSON do IBGE."""
    with open(geojson_path, encoding="utf-8") as f:
        gj = json.load(f)
    geom = gj["features"][0]["geometry"]
    gtype = geom["type"]
    polys_km: list[list[tuple[float, float]]] = []
    if gtype == "MultiPolygon":
        for poly in geom["coordinates"]:
            ring = poly[0]
            polys_km.append([lonlat_to_km(lon, lat) for lon, lat in ring])
    elif gtype == "Polygon":
        ring = geom["coordinates"][0]
        polys_km.append([lonlat_to_km(lon, lat) for lon, lat in ring])
    else:
        raise ValueError(f"Tipo de geometria não suportado: {gtype}")
    return polys_km


def load_accidents(csv_path: str, hex_size_km: float):
    hex_stats: dict[tuple[int, int], list[int]] = defaultdict(lambda: [0, 0, 0])
    reg_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # total, grave_fatal, fatais
    total_valid = 0
    missing_geo = 0
    invalid_date = 0

    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter=";"):
            dt = (row.get("data") or "").strip()[:10]
            if not dt or dt < "2021-01-01" or dt > "2026-09-30":
                invalid_date += 1
                continue

            lo_s = (row.get("longitude") or "").strip().replace(",", ".")
            la_s = (row.get("latitude") or "").strip().replace(",", ".")
            if not lo_s or not la_s:
                missing_geo += 1
                continue

            lon, lat = float(lo_s), float(la_s)
            x, y = lonlat_to_km(lon, lat)
            h = km_to_hex(x, y, hex_size_km)

            fatais = int(float(row.get("fatais") or 0))
            feridos_gr = int(float(row.get("feridos_gr") or 0))
            is_severe = 1 if (fatais > 0 or feridos_gr > 0) else 0

            hex_stats[h][0] += 1
            hex_stats[h][1] += is_severe
            hex_stats[h][2] += fatais

            reg = (row.get("regiao") or "").strip()
            if reg:
                reg_stats[reg][0] += 1
                reg_stats[reg][1] += is_severe
                reg_stats[reg][2] += fatais

            total_valid += 1

    return hex_stats, reg_stats, total_valid, missing_geo, invalid_date


# ---------------------------------------------------------------------------
# Geração do SVG
# ---------------------------------------------------------------------------

def build_svg(
    polys_km: list[list[tuple[float, float]]],
    hex_stats: dict[tuple[int, int], list[int]],
    reg_stats: dict[str, list[int]],
    total_valid: int,
    missing_geo: int,
    invalid_date: int,
    hex_size_km: float = 0.65,
    min_n_sev: int = 20,
) -> str:
    W, H = 1400, 1050
    FONT = "'Segoe UI', 'Inter', 'Helvetica Neue', Arial, sans-serif"

    # Bounding box do contorno em km
    all_x = [p[0] for ring in polys_km for p in ring]
    all_y = [p[1] for ring in polys_km for p in ring]
    min_x, max_x = min(all_x), max(all_x)
    min_y, max_y = min(all_y), max(all_y)
    span_x = max_x - min_x
    span_y = max_y - min_y

    # Área interna de cada mapa (painéis A e B)
    MAP_TOP = 186.0
    MAP_H = 516.0
    MAP_W = 592.0
    PANEL_A_X0 = 40.0
    PANEL_B_X0 = 720.0
    PANEL_W = 640.0

    # Escala única mantendo proporção real em km (1:1)
    pad = 10.0
    scale = min((MAP_W - 2 * pad) / span_x, (MAP_H - 2 * pad) / span_y)
    draw_w = span_x * scale
    draw_h = span_y * scale

    def make_projector(panel_x0: float):
        # Desloca ligeiramente o mapa para a direita dentro do painel para deixar
        # espaço limpo na margem esquerda (Lago Guaíba) para anotações sem sobreposição
        ox = panel_x0 + (PANEL_W - draw_w) / 2.0 + 36.0
        oy = MAP_TOP + (MAP_H - draw_h) / 2.0

        def proj(x_km: float, y_km: float) -> tuple[float, float]:
            sx = ox + (x_km - min_x) * scale
            sy = oy + (max_y - y_km) * scale
            return sx, sy

        return proj, ox, oy

    proj_a, ox_a, oy_a = make_projector(PANEL_A_X0)
    proj_b, ox_b, oy_b = make_projector(PANEL_B_X0)

    def poly_path(proj) -> str:
        parts = []
        for ring in polys_km:
            coords = [proj(x, y) for x, y in ring]
            d = "M " + " L ".join(f"{sx:.2f},{sy:.2f}" for sx, sy in coords) + " Z"
            parts.append(d)
        return " ".join(parts)

    path_a = poly_path(proj_a)
    path_b = poly_path(proj_b)

    # Estatísticas para normalização das cores
    max_vol = max(v[0] for v in hex_stats.values())
    log_max = math.log10(max_vol)
    SEV_CAP = 18.0  # satura em 18%+ para destacar o gradiente 4%–18%

    def color_vol(n: int) -> str:
        t = math.log10(max(1, n)) / log_max
        return interp_palette(t, PALETTE_VOL)

    def color_sev(n: int, sev: int) -> str:
        if n < min_n_sev:
            return "#E2E8F0"
        pct = (sev / n) * 100.0
        t = min(pct, SEV_CAP) / SEV_CAP
        return interp_palette(t, PALETTE_SEV)

    # Montagem do SVG
    svg: list[str] = []
    svg.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">')

    # Defs: gradientes das barras de cor e clipPaths do município
    svg.append("  <defs>")
    svg.append(f'    <clipPath id="clip-poa-a"><path d="{path_a}"/></clipPath>')
    svg.append(f'    <clipPath id="clip-poa-b"><path d="{path_b}"/></clipPath>')

    svg.append('    <linearGradient id="grad-vol" x1="0%" y1="0%" x2="100%" y2="0%">')
    for pos, col in PALETTE_VOL:
        svg.append(f'      <stop offset="{pos * 100:.0f}%" stop-color="{col}"/>')
    svg.append("    </linearGradient>")

    svg.append('    <linearGradient id="grad-sev" x1="0%" y1="0%" x2="100%" y2="0%">')
    for pos, col in PALETTE_SEV:
        svg.append(f'      <stop offset="{pos * 100:.0f}%" stop-color="{col}"/>')
    svg.append("    </linearGradient>")
    svg.append("  </defs>")

    # Fundo geral
    svg.append(f'  <rect width="{W}" height="{H}" fill="#FFFFFF"/>')

    # Cabeçalho
    svg.append(
        f'  <text x="40" y="46" font-family="{FONT}" font-size="25" font-weight="700" fill="#0F172A">'
        f"Geografia do Risco no Trânsito de Porto Alegre (2021–2026)</text>"
    )
    # svg.append(
    #     f'  <text x="40" y="74" font-family="{FONT}" font-size="14.5" fill="#475569">'
    #     f"Onde ocorrem mais acidentes não é onde o trânsito é mais grave: o volume concentra-se no eixo Centro–Leste–Norte, "
    #     f"mas a severidade desloca-se para a Zona Sul e vias periféricas.</text>"
    # )
    svg.append('  <line x1="40" y1="92" x2="1360" y2="92" stroke="#E2E8F0" stroke-width="1.2"/>')

    # -----------------------------------------------------------------------
    # Função auxiliar para desenhar cada painel de mapa
    # -----------------------------------------------------------------------
    def render_map_panel(
        panel_x0: float,
        title: str,
        subtitle: str,
        path_d: str,
        clip_id: str,
        proj,
        mode: str,
    ):
        # Cartão de fundo
        svg.append(
            f'  <rect x="{panel_x0:.0f}" y="108" width="{PANEL_W:.0f}" height="672" rx="12" '
            f'fill="#F8FAFC" stroke="#E2E8F0" stroke-width="1.2"/>'
        )
        # Título e subtítulo do painel
        svg.append(
            f'  <text x="{panel_x0 + 22:.0f}" y="138" font-family="{FONT}" font-size="17" '
            f'font-weight="700" fill="#0F172A">{escape(title)}</text>'
        )
        svg.append(
            f'  <text x="{panel_x0 + 22:.0f}" y="160" font-family="{FONT}" font-size="12.5" '
            f'fill="#475569">{escape(subtitle)}</text>'
        )

        # Fundo suave do contorno de Porto Alegre (áreas sem ocorrências)
        svg.append(f'  <path d="{path_d}" fill="#F1F5F9" stroke="none"/>')

        # Hexágonos recortados pelo contorno oficial do município
        svg.append(f'  <g clip-path="url(#{clip_id})">')
        # Ordena para desenhar células de baixa amostra por baixo e maiores por cima
        ordered = sorted(hex_stats.items(), key=lambda kv: kv[1][0])
        for (q, r), (cnt, sev, _fat) in ordered:
            fill = color_vol(cnt) if mode == "vol" else color_sev(cnt, sev)
            verts = [proj(vx, vy) for vx, vy in hex_vertices_km(q, r, hex_size_km)]
            pts_str = " ".join(f"{sx:.2f},{sy:.2f}" for sx, sy in verts)
            stroke = "#FFFFFF" if (mode == "vol" or cnt >= min_n_sev) else "#CBD5E1"
            svg.append(
                f'    <polygon points="{pts_str}" fill="{fill}" stroke="{stroke}" '
                f'stroke-width="0.6" stroke-linejoin="round"/>'
            )
        svg.append("  </g>")

        # Contorno oficial de Porto Alegre por cima para nitidez máxima
        svg.append(
            f'  <path d="{path_d}" fill="none" stroke="#334155" stroke-width="1.5" '
            f'stroke-linejoin="round"/>'
        )

        # Rótulo geográfico sutil do Lago Guaíba (a oeste do contorno, entre as anotações)
        gx, gy = proj(*lonlat_to_km(-51.288, -30.075))
        svg.append(
            f'  <text x="{gx - 28:.1f}" y="{gy:.1f}" font-family="{FONT}" font-size="11.5" '
            f'font-style="italic" fill="#94A3B8" text-anchor="middle">Lago</text>'
        )
        svg.append(
            f'  <text x="{gx - 28:.1f}" y="{gy + 14:.1f}" font-family="{FONT}" font-size="11.5" '
            f'font-style="italic" fill="#94A3B8" text-anchor="middle">Guaíba</text>'
        )

        # Anotações de referência (Centro e Zona Sul) com linhas-guia limpas
        cx_c, cy_c = proj(*lonlat_to_km(-51.222, -30.032))
        ax_c = panel_x0 + 26.0
        ay_c = cy_c - 8.0
        centro_pct = reg_stats["CENTRO"][1] / reg_stats["CENTRO"][0] * 100.0
        sul_pct = reg_stats["SUL"][1] / reg_stats["SUL"][0] * 100.0

        svg.append(
            f'  <circle cx="{cx_c:.1f}" cy="{cy_c:.1f}" r="3.5" fill="#0F172A" stroke="#FFFFFF" stroke-width="1.2"/>'
        )
        svg.append(
            f'  <line x1="{ax_c + 116:.1f}" y1="{ay_c + 4:.1f}" x2="{cx_c - 5:.1f}" y2="{cy_c:.1f}" '
            f'stroke="#334155" stroke-width="1" stroke-dasharray="3,2"/>'
        )
        if mode == "vol":
            lbl_c1, lbl_c2 = "Centro Histórico", f"Pico: {fmt_int(max_vol)}/hex"
            col_c2 = "#1D4ED8"
        else:
            lbl_c1, lbl_c2 = "Centro Histórico", f"Menor grav.: {fmt_pt(centro_pct)}%"
            col_c2 = "#475569"
        svg.append(
            f'  <text x="{ax_c:.1f}" y="{ay_c:.1f}" font-family="{FONT}" font-size="11.5" '
            f'font-weight="700" fill="#0F172A">{lbl_c1}</text>'
        )
        svg.append(
            f'  <text x="{ax_c:.1f}" y="{ay_c + 14:.1f}" font-family="{FONT}" font-size="11" '
            f'font-weight="600" fill="{col_c2}">{lbl_c2}</text>'
        )

        # Anotação Zona Sul
        cx_s, cy_s = proj(*lonlat_to_km(-51.205, -30.125))
        ax_s = panel_x0 + 26.0
        ay_s = cy_s + 52.0
        svg.append(
            f'  <circle cx="{cx_s:.1f}" cy="{cy_s:.1f}" r="3.5" fill="#991B1B" stroke="#FFFFFF" stroke-width="1.2"/>'
        )
        svg.append(
            f'  <line x1="{ax_s + 118:.1f}" y1="{ay_s - 6:.1f}" x2="{cx_s - 5:.1f}" y2="{cy_s + 3:.1f}" '
            f'stroke="#991B1B" stroke-width="1" stroke-dasharray="3,2"/>'
        )
        if mode == "vol":
            lbl_s1, lbl_s2 = "Zona Sul", f"{fmt_int(reg_stats['SUL'][0])} acidentes"
            col_s2 = "#475569"
        else:
            lbl_s1, lbl_s2 = "Zona Sul", f"Maior grav.: {fmt_pt(sul_pct)}%"
            col_s2 = "#B91C1C"
        svg.append(
            f'  <text x="{ax_s:.1f}" y="{ay_s:.1f}" font-family="{FONT}" font-size="11.5" '
            f'font-weight="700" fill="#0F172A">{lbl_s1}</text>'
        )
        svg.append(
            f'  <text x="{ax_s:.1f}" y="{ay_s + 14:.1f}" font-family="{FONT}" font-size="11" '
            f'font-weight="600" fill="{col_s2}">{lbl_s2}</text>'
        )

        # Escala gráfica (5 km) e seta Norte no canto inferior direito do mapa
        bar_len = 5.0 * scale
        bx = panel_x0 + PANEL_W - 26.0 - bar_len
        by = 684.0
        svg.append(
            f'  <line x1="{bx:.1f}" y1="{by:.1f}" x2="{bx + bar_len:.1f}" y2="{by:.1f}" '
            f'stroke="#334155" stroke-width="2"/>'
        )
        svg.append(f'  <line x1="{bx:.1f}" y1="{by - 4:.1f}" x2="{bx:.1f}" y2="{by + 4:.1f}" stroke="#334155" stroke-width="1.5"/>')
        svg.append(f'  <line x1="{bx + bar_len:.1f}" y1="{by - 4:.1f}" x2="{bx + bar_len:.1f}" y2="{by + 4:.1f}" stroke="#334155" stroke-width="1.5"/>')
        svg.append(
            f'  <text x="{bx + bar_len / 2:.1f}" y="{by - 7:.1f}" font-family="{FONT}" '
            f'font-size="10.5" fill="#475569" text-anchor="middle">5 km</text>'
        )

        # Rosa dos ventos minimalista (N) no canto superior direito do mapa
        nx, ny = panel_x0 + PANEL_W - 38.0, 212.0
        svg.append(f'  <polygon points="{nx:.1f},{ny - 12:.1f} {nx - 5:.1f},{ny + 4:.1f} {nx:.1f},{ny:.1f} {nx + 5:.1f},{ny + 4:.1f}" fill="#334155"/>')
        svg.append(
            f'  <text x="{nx:.1f}" y="{ny - 16:.1f}" font-family="{FONT}" font-size="11" '
            f'font-weight="700" fill="#334155" text-anchor="middle">N</text>'
        )

        # Barra de legenda contínua no rodapé do painel
        lg_x = panel_x0 + 28.0
        lg_y = 724.0
        if mode == "vol":
            lg_w = 420.0
            svg.append(
                f'  <rect x="{lg_x:.0f}" y="{lg_y:.0f}" width="{lg_w:.0f}" height="12" rx="3" '
                f'fill="url(#grad-vol)" stroke="#CBD5E1" stroke-width="0.8"/>'
            )
            ticks = [1, 10, 50, 250, 1000, max_vol]
            for val in ticks:
                tx = lg_x + (math.log10(val) / log_max) * lg_w
                lbl = fmt_int(val) if val != max_vol else f"{fmt_int(val)}"
                svg.append(f'  <line x1="{tx:.1f}" y1="{lg_y + 12:.0f}" x2="{tx:.1f}" y2="{lg_y + 16:.0f}" stroke="#64748B" stroke-width="1"/>')
                svg.append(
                    f'  <text x="{tx:.1f}" y="{lg_y + 29:.0f}" font-family="{FONT}" font-size="10.5" '
                    f'fill="#475569" text-anchor="middle">{lbl}</text>'
                )
            svg.append(
                f'  <text x="{lg_x + lg_w + 14:.0f}" y="{lg_y + 10:.0f}" font-family="{FONT}" '
                f'font-size="11" fill="#475569">acidentes / hex</text>'
            )
        else:
            lg_w = 340.0
            svg.append(
                f'  <rect x="{lg_x:.0f}" y="{lg_y:.0f}" width="{lg_w:.0f}" height="12" rx="3" '
                f'fill="url(#grad-sev)" stroke="#CBD5E1" stroke-width="0.8"/>'
            )
            for pct in [0, 5, 10, 15, 18]:
                tx = lg_x + (pct / SEV_CAP) * lg_w
                lbl = f"{pct}%" if pct < 18 else "18%+"
                svg.append(f'  <line x1="{tx:.1f}" y1="{lg_y + 12:.0f}" x2="{tx:.1f}" y2="{lg_y + 16:.0f}" stroke="#64748B" stroke-width="1"/>')
                svg.append(
                    f'  <text x="{tx:.1f}" y="{lg_y + 29:.0f}" font-family="{FONT}" font-size="10.5" '
                    f'fill="#475569" text-anchor="middle">{lbl}</text>'
                )
            # Swatch para n < 20
            sx_na = lg_x + lg_w + 26.0
            svg.append(
                f'  <rect x="{sx_na:.0f}" y="{lg_y:.0f}" width="16" height="12" rx="2" '
                f'fill="#E2E8F0" stroke="#94A3B8" stroke-width="0.8"/>'
            )
            svg.append(
                f'  <text x="{sx_na + 22:.0f}" y="{lg_y + 10:.0f}" font-family="{FONT}" '
                f'font-size="11" fill="#475569">n &lt; {min_n_sev} (baixa amostra)</text>'
            )

    render_map_panel(
        PANEL_A_X0,
        "A. Volume de Acidentes",
        "Total de ocorrências por hexágono (~1,1 km de largura; escala logarítmica)",
        path_a,
        "clip-poa-a",
        proj_a,
        mode="vol",
    )

    render_map_panel(
        PANEL_B_X0,
        "B. Taxa de Gravidade (% Graves ou Fatais)",
        f"Proporção de acidentes com feridos graves ou óbitos (células com n ≥ {min_n_sev})",
        path_b,
        "clip-poa-b",
        proj_b,
        mode="sev",
    )

    # -----------------------------------------------------------------------
    # Painel C: Resumo comparativo por Região EPTC (ordenado por gravidade)
    # -----------------------------------------------------------------------
    svg.append(
        '  <rect x="40" y="798" width="1320" height="196" rx="12" '
        'fill="#F8FAFC" stroke="#E2E8F0" stroke-width="1.2"/>'
    )
    svg.append(
        f'  <text x="62" y="826" font-family="{FONT}" font-size="16" font-weight="700" fill="#0F172A">'
        f"C. Síntese por Região EPTC — Volume vs. Gravidade e Letalidade</text>"
    )
    svg.append(
        f'  <text x="62" y="845" font-family="{FONT}" font-size="12" fill="#475569">'
        f"Regiões ordenadas da maior para a menor taxa de gravidade</text>"
    )

    regions_ordered = sorted(
        ["SUL", "LESTE", "NORTE", "CENTRO"],
        key=lambda r: reg_stats[r][1] / reg_stats[r][0],
        reverse=True,
    )

    # Cabeçalhos das 3 colunas de barras
    col1_x, col1_w = 175.0, 250.0   # Volume
    col2_x, col2_w = 575.0, 250.0   # % Graves/Fatais
    col3_x, col3_w = 985.0, 220.0   # Óbitos / 1.000 acidentes

    svg.append(f'  <text x="{col1_x:.0f}" y="870" font-family="{FONT}" font-size="12" font-weight="700" fill="#1E3A8A">Acidentes georreferenciados</text>')
    svg.append(f'  <text x="{col2_x:.0f}" y="870" font-family="{FONT}" font-size="12" font-weight="700" fill="#C2410C">Taxa de gravidade (% graves/fatais)</text>')
    svg.append(f'  <text x="{col3_x:.0f}" y="870" font-family="{FONT}" font-size="12" font-weight="700" fill="#991B1B">Letalidade (óbitos / 1.000 acidentes)</text>')

    max_reg_vol = max(reg_stats[r][0] for r in regions_ordered)
    max_reg_sev = max(reg_stats[r][1] / reg_stats[r][0] * 100.0 for r in regions_ordered)
    max_reg_let = max(reg_stats[r][2] / reg_stats[r][0] * 1000.0 for r in regions_ordered)

    for idx, reg in enumerate(regions_ordered):
        y = 884.0 + idx * 25.0
        tot, sev, fat = reg_stats[reg]
        sev_pct = sev / tot * 100.0
        let_1k = fat / tot * 1000.0
        is_sul = (reg == "SUL")

        # Nome da região
        svg.append(
            f'  <text x="158" y="{y + 13:.0f}" font-family="{FONT}" font-size="12.5" '
            f'font-weight="{"700" if is_sul else "600"}" fill="{"#991B1B" if is_sul else "#1E293B"}" '
            f'text-anchor="end">{reg}</text>'
        )

        # Barra 1: Volume
        w1 = (tot / max_reg_vol) * col1_w
        svg.append(f'  <rect x="{col1_x:.0f}" y="{y:.0f}" width="{col1_w:.0f}" height="16" rx="3" fill="#E2E8F0"/>')
        svg.append(f'  <rect x="{col1_x:.0f}" y="{y:.0f}" width="{w1:.1f}" height="16" rx="3" fill="{"#3B82F6" if not is_sul else "#60A5FA"}"/>')
        svg.append(
            f'  <text x="{col1_x + w1 + 8:.1f}" y="{y + 12.5:.1f}" font-family="{FONT}" '
            f'font-size="11.5" font-weight="600" fill="#1E293B">{fmt_int(tot)}</text>'
        )

        # Barra 2: % Graves/Fatais
        w2 = (sev_pct / max_reg_sev) * col2_w
        svg.append(f'  <rect x="{col2_x:.0f}" y="{y:.0f}" width="{col2_w:.0f}" height="16" rx="3" fill="#E2E8F0"/>')
        svg.append(f'  <rect x="{col2_x:.0f}" y="{y:.0f}" width="{w2:.1f}" height="16" rx="3" fill="{"#EA580C" if is_sul else "#FB923C"}"/>')
        svg.append(
            f'  <text x="{col2_x + w2 + 8:.1f}" y="{y + 12.5:.1f}" font-family="{FONT}" '
            f'font-size="11.5" font-weight="{"700" if is_sul else "600"}" fill="{"#9A3412" if is_sul else "#1E293B"}">'
            f"{fmt_pt(sev_pct)}% ({fmt_int(sev)})</text>"
        )

        # Barra 3: Letalidade / 1.000
        w3 = (let_1k / max_reg_let) * col3_w
        svg.append(f'  <rect x="{col3_x:.0f}" y="{y:.0f}" width="{col3_w:.0f}" height="16" rx="3" fill="#E2E8F0"/>')
        svg.append(f'  <rect x="{col3_x:.0f}" y="{y:.0f}" width="{w3:.1f}" height="16" rx="3" fill="{"#B91C1C" if is_sul else "#F87171"}"/>')
        svg.append(
            f'  <text x="{col3_x + w3 + 8:.1f}" y="{y + 12.5:.1f}" font-family="{FONT}" '
            f'font-size="11.5" font-weight="{"700" if is_sul else "600"}" fill="{"#991B1B" if is_sul else "#1E293B"}">'
            f"{fmt_pt(let_1k)} ({fat} óbitos)</text>"
        )

    # Rodapé de fontes e metodologia
    svg.append(
        f'  <text x="42" y="1024" font-family="{FONT}" font-size="11.5" fill="#64748B">'
        f"Fontes: EPTC / Prefeitura de Porto Alegre (cat_acidentes.csv, jan/2021–set/2026; n = {fmt_int(total_valid)} registros georreferenciados; "
        f"excluídos {fmt_int(missing_geo)} sem coordenadas e {invalid_date} com datas futuras inválidas) e IBGE (Malha Municipal 4314902).</text>"
    )

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    root = resolve_root()
    csv_path = os.path.join(root, "dataset", "cat_acidentes.csv")
    geojson_path = os.path.join(root, "dataset", "porto_alegre_ibge.geojson")
    out_path = os.path.join(root, "vis_mapa_hexagonos_poa.svg")

    hex_size_km = 0.65
    min_n_sev = 20

    polys_km = load_poa_polygons(geojson_path)
    hex_stats, reg_stats, total_valid, missing_geo, invalid_date = load_accidents(csv_path, hex_size_km)
    svg_text = build_svg(
        polys_km=polys_km,
        hex_stats=hex_stats,
        reg_stats=reg_stats,
        total_valid=total_valid,
        missing_geo=missing_geo,
        invalid_date=invalid_date,
        hex_size_km=hex_size_km,
        min_n_sev=min_n_sev,
    )

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg_text)

    print(f"SVG gerado com sucesso: {out_path}")
    print(f"Registros georreferenciados válidos: {total_valid} (sem coord: {missing_geo}, data inválida: {invalid_date})")
    print(f"Hexágonos ativos: {len(hex_stats)} | Com n >= {min_n_sev}: {sum(1 for v in hex_stats.values() if v[0] >= min_n_sev)}")


if __name__ == "__main__":
    main()
