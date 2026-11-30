#!/usr/bin/env python3
"""Genera tarjetas SVG (tema gruvbox) a partir de la API pública de stats.fm.

Uso: python statsfm_cards.py <usuario> <directorio_salida> [rango]
rango: weeks (4 semanas) | months (6 meses) | lifetime
Solo usa la librería estándar. Las imágenes se incrustan en base64 porque
GitHub no carga imágenes externas dentro de un SVG.
"""
import base64
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape

API = "https://api.stats.fm/api/v1"
UA = {"User-Agent": "readme-statsfm-cards/1.0"}

BG, BG1, BG2 = "#282828", "#3c3836", "#504945"
FG, GRAY = "#ebdbb2", "#a89984"
YELLOW, ORANGE, GREEN, AQUA = "#fabd2f", "#fe8019", "#b8bb26", "#8ec07c"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
W = 420
RANGE_LABEL = {"weeks": "últimas 4 semanas", "months": "últimos 6 meses", "lifetime": "desde siempre"}


def get(path):
    req = urllib.request.Request(API + path, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def small(url):
    """Pide versiones pequeñas de las imágenes para que el SVG pese poco."""
    if not url:
        return url
    url = url.replace("ab67616d0000b273", "ab67616d00004851")  # portada 640 -> 64
    url = url.replace("ab67616d00001e02", "ab67616d00004851")  # portada 300 -> 64
    url = re.sub(r"ab6761610000(5174|e5eb)", "ab6761610000f178", url)  # artista -> 160
    url = re.sub(r"/\d+x\d+bb\.(jpg|webp|png)$", r"/120x120bb.\1", url)  # Apple Music
    return url


def data_uri(url):
    if not url:
        return None
    try:
        req = urllib.request.Request(small(url), headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            mime = r.headers.get_content_type() or "image/jpeg"
            return f"data:{mime};base64," + base64.b64encode(r.read()).decode()
    except Exception as e:  # una imagen rota no debe tumbar la tarjeta
        print(f"aviso: no se pudo bajar {url}: {e}", file=sys.stderr)
        return None


def cut(text, n):
    text = text or ""
    return escape(text if len(text) <= n else text[: n - 1].rstrip() + "…")


def fmt(n):
    return f"{n:,}".replace(",", ".")


def card(height, title, subtitle, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{height}" viewBox="0 0 {W} {height}" role="img" aria-label="{escape(title)}">
<style>
  text {{ font-family: {FONT}; }}
  .t {{ fill: {YELLOW}; font-size: 17px; font-weight: 700; }}
  .s {{ fill: {GRAY}; font-size: 12px; }}
  .n {{ fill: {FG}; font-size: 14px; font-weight: 600; }}
  .a {{ fill: {GRAY}; font-size: 12px; }}
  .p {{ fill: {ORANGE}; font-size: 14px; font-weight: 700; }}
  .c {{ fill: {AQUA}; font-size: 12px; font-weight: 600; }}
  .row {{ animation: in .5s ease-out both; }}
  @keyframes in {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
</style>
<rect x="0.5" y="0.5" width="{W - 1}" height="{height - 1}" rx="10" fill="{BG}" stroke="{BG2}"/>
<text x="20" y="32" class="t">{escape(title)}</text>
<text x="{W - 20}" y="32" class="s" text-anchor="end">{escape(subtitle)}</text>
{body}
</svg>
"""


def image(href, x, y, size, round_=False, uid="i"):
    if not href:
        return f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{size // 2 if round_ else 6}" fill="{BG1}"/>'
    r = size / 2 if round_ else 6
    return (
        f'<clipPath id="{uid}"><rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{r}"/></clipPath>'
        f'<image x="{x}" y="{y}" width="{size}" height="{size}" preserveAspectRatio="xMidYMid slice" '
        f'clip-path="url(#{uid})" href="{href}" xlink:href="{href}"/>'
    )


def top_list(kind, items, rng):
    row_h, top = 58, 52
    rows = []
    for i, it in enumerate(items):
        y = top + i * row_h
        if kind == "tracks":
            t = it["track"]
            name = t["name"]
            sub = ", ".join(a["name"] for a in t.get("artists", []))
            img = data_uri((t.get("albums") or [{}])[0].get("image"))
            rnd = False
        else:
            a = it["artist"]
            name, sub = a["name"], ", ".join(a.get("genres", [])[:2])
            img = data_uri(a.get("image"))
            rnd = True
        mins = round(it.get("playedMs", 0) / 60000)
        rows.append(
            f'<g class="row" style="animation-delay:{i * 120}ms">'
            f'<text x="20" y="{y + 29}" class="p">{i + 1}</text>'
            f'{image(img, 42, y + 4, 44, rnd, f"{kind}{i}")}'
            f'<text x="98" y="{y + 22}" class="n">{cut(name, 30)}</text>'
            f'<text x="98" y="{y + 40}" class="a">{cut(sub, 38)}</text>'
            f'<text x="{W - 20}" y="{y + 22}" class="c" text-anchor="end">{fmt(it.get("streams", 0))} streams</text>'
            f'<text x="{W - 20}" y="{y + 40}" class="a" text-anchor="end">{fmt(mins)} min</text>'
            f"</g>"
        )
    title = "Top canciones" if kind == "tracks" else "Top artistas"
    return card(top + len(items) * row_h + 10, title, RANGE_LABEL[rng], "\n".join(rows))


def overview(stats, rng):
    s = stats["items"]
    card_ = s.get("cardinality", {})
    cells = [
        (fmt(round(s.get("durationMs", 0) / 60000)), "minutos", YELLOW),
        (fmt(s.get("count", 0)), "streams", ORANGE),
        (fmt(card_.get("tracks", 0)), "canciones", GREEN),
        (fmt(card_.get("artists", 0)), "artistas", AQUA),
    ]
    cw = (W - 40) / 4
    body = []
    for i, (val, label, color) in enumerate(cells):
        cx = 20 + cw * i + cw / 2
        body.append(
            f'<g class="row" style="animation-delay:{i * 120}ms">'
            f'<rect x="{20 + cw * i + 4}" y="50" width="{cw - 8}" height="70" rx="8" fill="{BG1}"/>'
            f'<text x="{cx}" y="84" text-anchor="middle" style="fill:{color};font-size:20px;font-weight:700">{val}</text>'
            f'<text x="{cx}" y="105" text-anchor="middle" class="a">{label}</text></g>'
        )
    hours = round(s.get("durationMs", 0) / 3_600_000)
    body.append(f'<text x="20" y="146" class="s">≈ {fmt(hours)} horas de música</text>')
    return card(162, "Mi música", RANGE_LABEL[rng], "\n".join(body))


def last_played(current, recent):
    item = (current or {}).get("item")
    if item and item.get("track"):
        t, label, color = item["track"], "Sonando ahora", GREEN
    elif recent.get("items"):
        r = recent["items"][0]
        t, color = r["track"], YELLOW
        when = datetime.fromisoformat(r["endTime"].replace("Z", "+00:00"))
        label = "Última escuchada · " + ago(when)
    else:
        return card(162, "Última escuchada", "", f'<text x="20" y="70" class="a">Nada por aquí todavía</text>')
    img = data_uri((t.get("albums") or [{}])[0].get("image"))
    album = (t.get("albums") or [{}])[0].get("name", "")
    body = (
        f'{image(img, 20, 56, 86, False, "cur")}'
        f'<text x="122" y="82" class="n" style="font-size:16px">{cut(t["name"], 30)}</text>'
        f'<text x="122" y="106" class="a">{cut(", ".join(a["name"] for a in t.get("artists", [])), 40)}</text>'
        f'<text x="122" y="127" class="s">{cut(album, 42)}</text>'
    )
    svg = card(162, label, "", body)
    return svg.replace(f'class="t">{escape(label)}', f'class="t" style="fill:{color}">{escape(label)}', 1)


def ago(when):
    secs = (datetime.now(timezone.utc) - when).total_seconds()
    if secs < 3600:
        return f"hace {max(1, int(secs // 60))} min"
    if secs < 86400:
        return f"hace {int(secs // 3600)} h"
    return f"hace {int(secs // 86400)} d"


def main():
    user = sys.argv[1]
    out = sys.argv[2]
    rng = sys.argv[3] if len(sys.argv) > 3 else "weeks"
    os.makedirs(out, exist_ok=True)
    base = f"/users/{user}"
    cards = {
        "statsfm-overview.svg": lambda: overview(get(f"{base}/streams/stats?range={rng}"), rng),
        "statsfm-top-tracks.svg": lambda: top_list("tracks", get(f"{base}/top/tracks?range={rng}&limit=5")["items"], rng),
        "statsfm-top-artists.svg": lambda: top_list("artists", get(f"{base}/top/artists?range={rng}&limit=5")["items"], rng),
        "statsfm-recent.svg": lambda: last_played(get(f"{base}/streams/current"), get(f"{base}/streams/recent?limit=1")),
    }
    for name, build in cards.items():
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(build())
        print("ok", name)


if __name__ == "__main__":
    main()
