#!/usr/bin/env python3
"""Draw the profile README images: an animated pixel room, an about card and a stats strip.

Everything comes from public data, with no secrets:
  - weather in Paris from Open-Meteo,
  - repositories, languages, stars and latest commits from the GitHub REST API,
  - contributions and streak from the public contribution calendar.
GITHUB_TOKEN is used when present (in GitHub Actions) only to raise the API rate limit.
Run: python3 scripts/build.py   (writes assets/room.svg, assets/about.svg, assets/stats.svg)
"""

from __future__ import annotations

import base64
import datetime as dt
import html
import json
import os
import re
import urllib.request
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

USER = "Ayyoub-Boulahri"
NAME = "AYYOUB BOULAHRI"
CITY = ("PARIS", 48.8566, 2.3522, "Europe/Paris")
ASSETS = Path(__file__).resolve().parent.parent / "assets"
CACHE = ASSETS / "data.json"  # last good values, used when an API call fails

# ---------------------------------------------------------------- fetching


def get(url: str, *, raw: bool = False, timeout: int = 20):
    headers = {"User-Agent": "profile-readme-builder", "Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        body = r.read()
    return body if raw else json.loads(body)


def fetch_weather():
    _, lat, lon, tz = CITY
    d = get(
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,weather_code,is_day&timezone={tz.replace('/', '%2F')}"
    )["current"]
    return {"temp": round(d["temperature_2m"]), "code": d["weather_code"], "day": bool(d["is_day"])}


def fetch_github():
    user = get(f"https://api.github.com/users/{USER}")
    repos = get(f"https://api.github.com/users/{USER}/repos?per_page=100&sort=pushed")
    own = [r for r in repos if not r["fork"]]
    skip = {"HTML", "CSS", "Rich Text Format", "Jupyter Notebook", "SCSS", "Makefile", "Dockerfile"}
    langs = [l for l, _ in Counter(r["language"] for r in own if r["language"] and r["language"] not in skip).most_common(8)]

    commits = []
    for r in own[:6]:
        if len(commits) >= 10:
            break
        try:
            for c in get(f"https://api.github.com/repos/{USER}/{r['name']}/commits?per_page=4&author={USER}"):
                msg = c["commit"]["message"].splitlines()[0].strip()
                if msg and not msg.lower().startswith("merge"):
                    commits.append(msg)
        except Exception:
            continue

    try:
        total_commits = get(f"https://api.github.com/search/commits?q=author:{USER}")["total_count"]
    except Exception:
        total_commits = None

    # All projects, private ones included, needs a personal token (secret PROFILE_TOKEN, read-only).
    # Without it only public repositories can be counted.
    projects = user["public_repos"]
    private_token = os.environ.get("PROFILE_TOKEN")
    if private_token:
        try:
            names, page = set(), 1
            while True:
                req = urllib.request.Request(
                    f"https://api.github.com/user/repos?visibility=all&affiliation=owner&per_page=100&page={page}",
                    headers={"Authorization": f"Bearer {private_token}", "User-Agent": "profile-readme-builder",
                             "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    batch = json.loads(resp.read())
                names.update(r["full_name"] for r in batch)
                if len(batch) < 100:
                    break
                page += 1
            print(f"projects: {len(names)} with the token ({sum(1 for _ in names)} owned)")
            projects = max(projects, len(names))
        except Exception as e:
            print(f"warning: private repository count failed ({e})")
    else:
        print("projects: no PROFILE_TOKEN, counting public repositories only")

    avatar = get(f"https://avatars.githubusercontent.com/u/{user['id']}?s=40", raw=True)
    return {
        "followers": user["followers"],
        "repos": user["public_repos"],
        "projects": projects,
        "stars": sum(r["stargazers_count"] for r in own),
        "langs": langs,
        "commits": commits[:10],
        "total_commits": total_commits,
        "avatar": base64.b64encode(avatar).decode(),
    }


def fetch_contributions():
    """Contributions in the last year and the best streak, from the public calendar page."""
    page = get(f"https://github.com/users/{USER}/contributions", raw=True).decode()
    by_id = {}
    for cell in re.findall(r"<td[^>]*data-date=[^>]*>", page):
        day, ident = re.search(r'data-date="([^"]+)"', cell), re.search(r'id="([^"]+)"', cell)
        if day and ident:
            by_id[ident.group(1)] = day.group(1)
    counts = {}
    for target, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)</tool-tip>', page):
        day = by_id.get(target)
        if not day:
            continue
        m = re.match(r"(\d[\d,]*) contribution", text)
        counts[day] = int(m.group(1).replace(",", "")) if m else 0
    total = sum(counts.values())
    best = run = 0
    for day in sorted(counts):
        run = run + 1 if counts[day] > 0 else 0
        best = max(best, run)
    return {"contributions": total, "streak": best}


def collect():
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    data = dict(cache)
    for name, fn in (("weather", fetch_weather), ("github", fetch_github), ("contrib", fetch_contributions)):
        try:
            data[name] = fn()
        except Exception as e:  # keep the last good values
            print(f"warning: {name} failed ({e}); using cached values")
    gh = data.get("github", {})
    if gh.get("total_commits") is None:
        gh["total_commits"] = cache.get("github", {}).get("total_commits", 0)
    CACHE.write_text(json.dumps({k: v for k, v in data.items()}, indent=1, sort_keys=True))
    return data


# ---------------------------------------------------------------- pixel font

FONT = {
    "A": "".join([".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"]), "B": "####.#...##...#####.#...##...#####.",
    "C": ".#####....#....#....#....#.....####", "D": "####.#...##...##...##...##...#####.",
    "E": "######....#....####.#....#....#####", "F": "######....#....####.#....#....#....",
    "G": ".#####....#....#.####...##...#.###.", "H": "#...##...##...#######...##...##...#",
    "I": "#####..#....#....#....#....#..#####", "J": "..###...#....#....#.#..#.#..#..##..",
    "K": "#...##..#.#.#..##...#.#..#..#.#...#", "L": "#....#....#....#....#....#....#####",
    "M": "#...###.###.#.##.#.##...##...##...#", "N": "#...###..##.#.##..###...##...##...#",
    "O": ".###.#...##...##...##...##...#.###.", "P": "####.#...##...#####.#....#....#....",
    "Q": ".###.#...##...##...##.#.##..#..##.#", "R": "####.#...##...#####.#.#..#..#.#...#",
    "S": ".#####....#.....###.....#....#####.", "T": "#####..#....#....#....#....#....#..",
    "U": "#...##...##...##...##...##...#.###.", "V": "#...##...##...##...##...#.#.#...#..",
    "W": "#...##...##...##.#.##.#.###.###...#", "X": "#...##...#.#.#...#...#.#.#...##...#",
    "Y": "#...##...#.#.#...#....#....#....#..", "Z": "#####....#...#...#...#...#....#####",
    "0": ".###.#...##..###.#.###..##...#.###.", "1": "..#...##....#....#....#....#...###.",
    "2": ".###.#...#....#...#...#...#...#####", "3": "####.....#....#.###.....#....#####.",
    "4": "...#...##..#.#.#..#.#####...#....#.", "5": "######....####.....#....##...#.###.",
    "6": ".###.#....#....####.#...##...#.###.", "7": "#####....#...#...#...#....#....#...",
    "8": ".###.#...##...#.###.#...##...#.###.", "9": ".###.#...##...#.####....#....#.###.",
    " ": "." * 35, ".": "." * 25 + ".##...##..", "-": "." * 15 + "#####" + "." * 15,
    ">": "#.....#.....#.....#...#...#...#....", "/": "....#....#...#...#...#...#....#....",
    ":": "".join([".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."]), "°": ".##..#..#.#..#..##.." + "." * 15,
    "+": "......#....#..#####..#....#........", "#": "".join([".#.#.", "#####", ".#.#.", ".#.#.", ".#.#.", "#####", ".#.#."]),
}


def pixel_text(text: str, x: float, y: float, px: float, fill: str, anchor: str = "start") -> str:
    """Text drawn as squares from a 5x7 bitmap font, so it looks the same everywhere."""
    adv = 6 * px
    width = len(text) * adv - px
    if anchor == "middle":
        x -= width / 2
    elif anchor == "end":
        x -= width
    d = []
    for i, ch in enumerate(text.upper()):
        g = FONT.get(ch, FONT[" "]).ljust(35, ".")
        for row in range(7):
            for col in range(5):
                if g[row * 5 + col] == "#":
                    d.append(f"M{x + i * adv + col * px:.1f} {y + row * px:.1f}h{px}v{px}h-{px}z")
    return f'<path fill="{fill}" d="{"".join(d)}"/>'


# ---------------------------------------------------------------- the room

S = 8  # one pixel of the room is 8 SVG units
W, H = 100, 46  # room size in room pixels
LANG_COLORS = {
    "Python": "#3572A5", "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Dart": "#00B4AB",
    "Java": "#b07219", "C": "#8d8d8d", "C++": "#f34b7d", "C#": "#178600", "PHP": "#4F5D95",
    "Kotlin": "#A97BFF", "Go": "#00ADD8", "Rust": "#dea584", "Shell": "#89e051", "Vue": "#41b883",
    "Swift": "#F05138", "GDScript": "#355570", "Lua": "#000080", "Ruby": "#701516",
}
ABBR = {"Python": "PY", "JavaScript": "JS", "TypeScript": "TS", "Dart": "DA", "Java": "JV", "C": "C",
        "C++": "C+", "C#": "C#", "PHP": "PH", "Kotlin": "KT", "Go": "GO", "Rust": "RS", "Shell": "SH"}


def r(x, y, w, h, fill, extra=""):
    return f'<rect x="{x * S}" y="{y * S}" width="{w * S}" height="{h * S}" fill="{fill}"{extra}/>'


def light(hex_color: str) -> bool:
    c = hex_color.lstrip("#")
    rr, gg, bb = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return 0.299 * rr + 0.587 * gg + 0.114 * bb > 150


def sky(weather) -> tuple[str, str]:
    """Background colour and animated layer for the window, from the WMO weather code."""
    code, day = weather["code"], weather["day"]
    kind = ("clear" if code <= 1 else "cloudy" if code <= 3 else "fog" if code in (45, 48)
            else "snow" if 71 <= code <= 77 or code in (85, 86) else "storm" if code >= 95 else "rain")
    colors = {
        ("clear", True): "#7ec8ff", ("cloudy", True): "#9db7d4", ("fog", True): "#b9c2cc",
        ("rain", True): "#6f8399", ("snow", True): "#a9b9cc", ("storm", True): "#4d5a6b",
    }
    bg = colors.get((kind, day), "#0d1633" if kind == "clear" else "#1c2540")
    x0, y0 = 7, 5  # window glass origin
    out = []
    if day and kind in ("clear", "cloudy"):
        out.append(r(x0 + 16, y0 + 2, 4, 4, "#ffd84d") + r(x0 + 17, y0 + 1, 2, 6, "#ffd84d") + r(x0 + 15, y0 + 3, 6, 2, "#ffd84d"))
    if not day:
        out.append(r(x0 + 17, y0 + 2, 3, 4, "#f4efd8") + r(x0 + 18, y0 + 2, 2, 1, bg) + r(x0 + 19, y0 + 3, 1, 2, bg))
        if kind == "clear":
            for i, (sx, sy) in enumerate([(2, 2), (6, 5), (10, 1), (13, 7), (4, 9), (21, 9), (8, 12)]):
                out.append(r(x0 + sx, y0 + sy, 1, 1, "#ffffff", f' class="tw" style="animation-delay:{i * 0.4:.1f}s"'))
    if kind in ("cloudy", "rain", "storm", "snow", "fog"):
        cloud = "#eef3f8" if day else "#5d6884"
        for i, (cx, cy, dur) in enumerate([(1, 2, 26), (12, 6, 34), (5, 10, 30)]):
            shape = r(cx, cy, 6, 2, cloud) + r(cx + 1, cy - 1, 3, 1, cloud) + r(cx + 2, cy + 2, 3, 1, cloud)
            out.append(f'<g class="drift" style="animation-duration:{dur}s;animation-delay:-{i * 9}s"><g transform="translate({x0 * S} {y0 * S})">{shape}</g></g>')
    if kind in ("rain", "storm"):
        for i in range(14):
            out.append(f'<rect class="rain" x="{(x0 + 1 + (i * 37) % 22) * S + 3}" y="{y0 * S}" width="2" height="9" fill="#cfe3ff" style="animation-delay:-{(i * 0.13) % 0.9:.2f}s"/>')
    if kind == "storm":
        out.append(f'<rect class="flash" x="{x0 * S}" y="{y0 * S}" width="{24 * S}" height="{14 * S}" fill="#fff"/>')
    if kind == "snow":
        for i in range(14):
            out.append(f'<rect class="snow" x="{(x0 + 1 + (i * 37) % 22) * S + 2}" y="{y0 * S}" width="4" height="4" fill="#fff" style="animation-delay:-{(i * 0.47) % 4:.2f}s"/>')
    if kind == "fog":
        out.append(f'<rect x="{x0 * S}" y="{(y0 + 8) * S}" width="{24 * S}" height="{4 * S}" fill="#fff" opacity=".35"/>')
    return bg, "".join(out), kind


def room(data) -> str:
    weather = data.get("weather", {"temp": 12, "code": 1, "day": True})
    gh = data.get("github", {})
    langs = gh.get("langs") or ["Python", "JavaScript", "Dart", "Java", "C"]
    commits = gh.get("commits") or ["building things"]
    bg, sky_layer, kind = sky(weather)
    now = dt.datetime.now(ZoneInfo(CITY[3]))

    p = []
    # wall with stripes, skirting and floor planks
    p.append(r(0, 0, W, 34, "#1b2236"))
    for x in range(0, W, 4):
        p.append(r(x, 0, 1, 34, "#20294a"))
    p.append(r(0, 33, W, 1, "#10151f"))
    p.append(r(0, 34, W, H - 34, "#5b3a22"))
    for y in (36, 39, 42, 45):
        p.append(r(0, y, W, 0.25, "#3f2816"))
    for i, y in enumerate((34, 36, 39, 42)):
        for x in range(i * 7 % 13, W, 13):
            p.append(r(x, y, 0.25, 3 if y > 34 else 2, "#3f2816"))

    # window with the live sky
    p.append(r(6, 4, 26, 16, "#0d1220"))
    p.append(f'<clipPath id="glass"><rect x="{7 * S}" y="{5 * S}" width="{24 * S}" height="{14 * S}"/></clipPath>')
    p.append(f'<g clip-path="url(#glass)">{r(7, 5, 24, 14, bg)}{sky_layer}</g>')
    p.append(r(18.5, 5, 1, 14, "#0d1220") + r(7, 11.5, 24, 1, "#0d1220"))
    p.append(r(5, 20, 28, 1.5, "#7a4f2c"))
    temp = f"{CITY[0]} {weather['temp']}°C"
    p.append(pixel_text(temp, 19 * S, 22.6 * S, 2, "#c9d3e8", "middle"))

    # name plate
    p.append(r(36, 2.5, 28, 6, "#10151f") + r(36.5, 3, 27, 5, "#f3ead3"))
    p.append(pixel_text(NAME, 50 * S, 4.3 * S, 2.2, "#1b2236", "middle"))

    # clock: hands set to Paris time when the picture was drawn, second hand turning
    cx, cy = 84 * S, 6 * S
    ha = (now.hour % 12 + now.minute / 60) * 30
    ma = now.minute * 6
    p.append(f'<circle cx="{cx}" cy="{cy}" r="{3.6 * S}" fill="#10151f"/><circle cx="{cx}" cy="{cy}" r="{3.1 * S}" fill="#f3ead3"/>')
    p.append(f'<g stroke="#1b2236" stroke-width="3" stroke-linecap="square"><line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - 13}" transform="rotate({ha:.0f} {cx} {cy})"/>'
             f'<line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - 19}" transform="rotate({ma:.0f} {cx} {cy})"/></g>')
    p.append(f'<line class="sec" x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - 20}" stroke="#e5534b" stroke-width="1.5" style="transform-origin:{cx}px {cy}px"/>')

    # shelves: a book per language, then a trophy and a VR headset
    p.append(r(78, 16, 20, 1, "#7a4f2c") + r(78, 25, 20, 1, "#7a4f2c"))
    x = 79
    for i, lang in enumerate(langs[:8]):
        color = LANG_COLORS.get(lang, "#9aa4b8")
        h = (5, 4.5, 5.5, 4, 5)[i % 5]
        p.append(r(x, 16 - h, 2, h, color) + r(x, 16 - h + 0.6, 2, 0.4, "#00000033"))
        ab = ABBR.get(lang, lang[:2].upper())
        for j, ch in enumerate(ab[:2]):
            p.append(pixel_text(ch, (x + 1) * S, (16 - h + 1.2 + j * 1.5) * S, 1.4, "#1b2236" if light(color) else "#ffffff", "middle"))
        x += 2.2
    # trophy (1st place, Break The Code)
    p.append(r(80, 19, 4, 2, "#f2c94c") + r(80.5, 21, 3, 1, "#f2c94c") + r(81.5, 22, 1, 2, "#d4a72c") + r(80.5, 24, 3, 1, "#d4a72c"))
    p.append(r(79, 19.5, 1, 1.5, "#d4a72c") + r(84, 19.5, 1, 1.5, "#d4a72c"))
    p.append(pixel_text("1", 82 * S, 19.4 * S, 1.6, "#8a6512", "middle"))
    # VR headset
    p.append(r(87, 21, 9, 4, "#2b3245") + r(87.5, 21.5, 8, 3, "#3a4360"))
    p.append(r(88.5, 22.2, 2.6, 1.6, "#58a6ff", ' class="glow"') + r(92, 22.2, 2.6, 1.6, "#58a6ff", ' class="glow"'))
    p.append(r(86, 22, 1, 1.5, "#2b3245") + r(96, 22, 1, 1.5, "#2b3245"))

    # desk, lamp, monitor, mug
    p.append(r(30, 28, 44, 1.5, "#8a5a32") + r(30, 29.5, 44, 0.5, "#5b3a22"))
    p.append(r(32, 30, 1.5, 8, "#6b4528") + r(70.5, 30, 1.5, 8, "#6b4528"))
    p.append(f'<polygon class="lamp" points="{34 * S},{20 * S} {38 * S},{20 * S} {44 * S},{28 * S} {28 * S},{28 * S}" fill="#ffe08a"/>')
    p.append(r(33, 18, 6, 2, "#f2c94c") + r(35.5, 20, 1, 8, "#cfd6e4") + r(34, 27.3, 4, 0.7, "#cfd6e4"))
    # monitor and its scrolling commits
    p.append(r(40, 12, 23, 14, "#2a3350") + r(41, 13, 21, 12, "#0b0f19"))
    p.append(r(50.5, 26, 2, 2, "#2a3350") + r(48, 27.4, 7, 0.6, "#2a3350"))
    lines = ["$ git log --oneline"] + [("› " + c)[:27] + ("…" if len(c) > 25 else "") for c in commits]
    step = 12
    block = "".join(
        f'<text x="{41.7 * S}" y="{13 * S + 14 + i * step}">{html.escape(t)}</text>' for i, t in enumerate(lines)
    )
    shift = len(lines) * step
    p.append(f'<clipPath id="screen"><rect x="{41 * S}" y="{13 * S}" width="{21 * S}" height="{12 * S}"/></clipPath>')
    p.append(
        f'<g clip-path="url(#screen)" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" fill="#7ee787">'
        f'<g class="scroll" style="animation-duration:{len(lines) * 2.2:.1f}s">{block}<g transform="translate(0 {shift})">{block}</g></g></g>'
    )
    p.append(f'<style>.scroll{{animation-name:scroll}}@keyframes scroll{{to{{transform:translateY(-{shift}px)}}}}</style>')
    p.append(r(41, 13, 21, 0.4, "#ffffff10"))
    # mug with steam
    p.append(r(64.5, 25.5, 3, 2.5, "#e8e4da") + r(67.5, 26, 1, 1.4, "#e8e4da"))
    for i, sx in enumerate((65.2, 66.4)):
        p.append(r(sx, 23, 0.5, 2, "#ffffff55", f' class="steam" style="animation-delay:{i * 0.9}s"'))

    # plant
    p.append(r(13, 33, 6, 5, "#a0522d") + r(12.5, 32.5, 7, 1, "#8b4513"))
    for lx, ly, lw in ((15.5, 24, 1), (13, 26, 3), (16.5, 25, 3), (14, 28.5, 2), (16.5, 29.5, 2.5), (15.5, 26, 1)):
        p.append(r(lx, ly, lw, 1, "#3fae5c"))
    p.append(r(15.5, 24, 1, 8.5, "#2f8a47"))

    # little robot on the floor, blinking
    p.append(r(83, 37, 2, 2, "#2f8a47") + r(89, 37, 2, 2, "#2f8a47"))
    p.append(r(82.5, 32, 9, 5, "#a8b2c4") + r(84, 33.5, 6, 2, "#5d6884"))
    p.append(r(84, 27, 6, 5, "#c9d1df") + r(84.8, 28.4, 1.4, 1.4, "#0b0f19", ' class="blink"') + r(87.8, 28.4, 1.4, 1.4, "#0b0f19", ' class="blink"'))
    p.append(r(86.6, 25.4, 0.6, 1.6, "#5d6884") + r(86.4, 24.6, 1, 1, "#e5534b", ' class="led"'))

    css = (
        "<style>"
        ".drift{animation:drift linear infinite}@keyframes drift{from{transform:translateX(-80px)}to{transform:translateX(200px)}}"
        ".rain{animation:rain .9s linear infinite}@keyframes rain{from{transform:translateY(-12px)}to{transform:translateY(116px)}}"
        ".snow{animation:snow 4s linear infinite}@keyframes snow{from{transform:translate(0,-8px)}50%{transform:translate(4px,52px)}to{transform:translate(0,116px)}}"
        ".flash{opacity:0;animation:flash 7s infinite}@keyframes flash{0%,93%,97%,100%{opacity:0}94%,96%{opacity:.7}}"
        ".tw{animation:tw 2.8s steps(2) infinite}@keyframes tw{50%{opacity:.2}}"
        ".sec{animation:sec 60s steps(60) infinite}@keyframes sec{to{transform:rotate(360deg)}}"
        ".lamp{opacity:.24;animation:lamp 5s infinite}@keyframes lamp{50%{opacity:.3}52%{opacity:.18}54%{opacity:.28}}"
        ".steam{animation:steam 1.8s ease-out infinite}@keyframes steam{from{opacity:0;transform:translateY(6px)}40%{opacity:1}to{opacity:0;transform:translateY(-10px)}}"
        ".blink{animation:blink 4s steps(1) infinite}@keyframes blink{0%,92%,100%{opacity:1}93%,97%{opacity:0}}"
        ".led{animation:led 1.6s steps(1) infinite}@keyframes led{50%{opacity:.25}}"
        ".glow{animation:glow 3s ease-in-out infinite}@keyframes glow{50%{opacity:.55}}"
        ".scroll{animation-timing-function:linear;animation-iteration-count:infinite}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        "</style>"
    )
    title = f"Pixel room: {kind} weather in Paris, my latest commits on the monitor, one book per language on the shelf"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W * S} {H * S}" width="{W * S}" height="{H * S}" '
        f'shape-rendering="crispEdges" role="img" aria-label="{html.escape(title)}"><title>{html.escape(title)}</title>'
        f'{css}<clipPath id="frame"><rect width="{W * S}" height="{H * S}" rx="12"/></clipPath>'
        f'<g clip-path="url(#frame)">{"".join(p)}</g></svg>'
    )


# ---------------------------------------------------------------- cards

CARD_W = 800
FONT_UI = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"
FONT_MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"


def card(height: int, body: str, label: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CARD_W} {height}" width="{CARD_W}" height="{height}" role="img" aria-label="{label}">'
        f'<title>{label}</title><rect x="1" y="1" width="{CARD_W - 2}" height="{height - 2}" rx="12" fill="#161b22" stroke="#30363d" stroke-width="2"/>'
        f"{body}</svg>"
    )


def about(data) -> str:
    gh = data.get("github", {})
    avatar = gh.get("avatar")
    lines = [
        "Software engineering student at ENIB and XR engineer apprentice",
        "at CEA-List: digital twins, VR/AR, simulation and AI.",
    ]
    meta = f"Paris, France  ·  CEA-List | ENIB  ·  {gh.get('followers', 0)} follower{'' if gh.get('followers', 0) == 1 else 's'}  ·  {gh.get('projects', gh.get('repos', 0))} projects"
    body = pixel_text("> ABOUT", 32, 30, 2, "#3fb950")
    body += f'<text x="32" y="86" font-family="{FONT_UI}" font-size="28" font-weight="700" fill="#f0f6fc">Ayyoub Boulahri</text>'
    for i, t in enumerate(lines):
        body += f'<text x="32" y="{118 + i * 22}" font-family="{FONT_UI}" font-size="16" fill="#c9d1d9">{html.escape(t)}</text>'
    body += f'<text x="32" y="182" font-family="{FONT_MONO}" font-size="12" fill="#8b949e">{html.escape(meta)}</text>'
    if avatar:
        body += (
            '<rect x="638" y="28" width="136" height="148" fill="#f3ead3"/><rect x="644" y="34" width="124" height="136" fill="#0d1117"/>'
            f'<image x="648" y="38" width="116" height="128" preserveAspectRatio="xMidYMid slice" style="image-rendering:pixelated" '
            f'href="data:image/jpeg;base64,{avatar}"/>'
        )
    return card(204, body, "About Ayyoub Boulahri")


def short(n: int) -> str:
    if n >= 1000:
        v = n / 1000
        return f"{v:.1f}K".replace(".0K", "K") if v < 10 else f"{v:.0f}K"
    return str(n)


def stats(data) -> str:
    gh, contrib = data.get("github", {}), data.get("contrib", {})
    items = [
        (short(gh.get("total_commits", 0) or 0), "COMMITS"),
        (short(contrib.get("contributions", 0)), "CONTRIBUTIONS"),
        (short(gh.get("projects", gh.get("repos", 0))), "PROJECTS"),
    ]
    body = ""
    for i, (value, label) in enumerate(items):
        x = 32 + i * 256
        body += pixel_text(value, x, 30, 5, "#f0f6fc")
        body += pixel_text(label, x, 82, 1.6, "#8b949e")
    body += f'<text x="{CARD_W - 24}" y="112" text-anchor="end" font-family="{FONT_MONO}" font-size="10" fill="#6e7681">commits all time · contributions over the last year · all projects</text>'
    return card(124, body, "GitHub stats: commits, contributions and projects")


def bust_cache():
    """GitHub's image proxy keeps old copies, so each image URL in the README carries a hash of its content."""
    import hashlib

    readme = ASSETS.parent / "README.md"
    text = readme.read_text()
    for name in ("room", "about", "stats"):
        digest = hashlib.sha1((ASSETS / f"{name}.svg").read_bytes()).hexdigest()[:8]
        text = re.sub(rf'src="assets/{name}\.svg(\?v=[0-9a-f]+)?"', f'src="assets/{name}.svg?v={digest}"', text)
    readme.write_text(text)


def main():
    ASSETS.mkdir(exist_ok=True)
    data = collect()
    (ASSETS / "room.svg").write_text(room(data))
    (ASSETS / "about.svg").write_text(about(data))
    (ASSETS / "stats.svg").write_text(stats(data))
    bust_cache()
    print("weather", data.get("weather"), "| langs", data.get("github", {}).get("langs"), "| contrib", data.get("contrib"))


if __name__ == "__main__":
    main()
