"""Build the neofetch-style profile card (dark_mode.svg + light_mode.svg).

Runs daily in GitHub Actions: refreshes followers, stars, repos, commits and lines of code
from your public repositories. If the refresh fails, it keeps the last values in stats.json,
so the card always renders.

    REFRESH=1 python scripts/build_card.py    # locally, refresh stats too
    python scripts/build_card.py              # locally, re-render from stats.json
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from loc import repo_stats  # noqa: E402

USER = "Anu5156"
# Set these as repository variables (Settings → Secrets and variables → Actions → Variables):
#   AUTHOR_EMAILS  comma-separated emails you commit with (used to count your commits/lines)
#   CONTACT_EMAIL  email shown in the card's Contact section (row is hidden if unset)
EMAILS = {e.strip().lower() for e in os.environ.get("AUTHOR_EMAILS", "").split(",") if e.strip()}
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "").strip()
PROGRAM_START = date(2024, 8, 1)   # B.Tech start (Aug 2024)

# ── Card content ──────────────────────────────────────────────────────────────
# Edit freely: ("kv", key, value) rows get dot leaders; ("sec", title) draws a rule.
PROFILE = [
    ("kv", "Role", "B.Tech CSE Undergraduate ('24-'28)"),
    ("kv", "Host", "Dayananda Sagar University, Bengaluru"),
    ("kv", "Kernel", "Backend Engineering + Applied GenAI"),
    ("kv", "Uptime", "{uptime}"),
    ("kv", "CGPA", "9.08 / 10"),
    ("gap",),
    ("kv", "Languages.Programming", "Java, Python, JS, TypeScript, SQL"),
    ("kv", "Languages.Web", "React, Next.js, HTML, CSS"),
    ("kv", "Frameworks", "FastAPI, Streamlit, Maven"),
    ("kv", "AI.Stack", "RAG, BM25, scikit-learn, Gemini, Groq"),
    ("kv", "Learning.Now", "DSA in Java, PySpark, MERN"),
    ("sec", "Experience"),
    ("kv", "Internship", "Data Analyst @ Bluestock Fintech '26"),
    ("kv", "Capstone", "Self-correcting tool-calling LLM agents"),
    ("kv", "Hackathons", "SIH '26, iQOO Top 100, HackerRank"),
    ("sec", "Contact"),
    ("kv", "Email", "{email}"),
    ("kv", "LinkedIn", "anushka-acharya-915016312"),
    ("kv", "Portfolio", "lustrous-axolotl-7c4cd8.netlify.app"),
    ("sec", "GitHub Stats"),
    ("stats",),
]

THEMES = {
    "dark": dict(bg="#0d1117", panel="#161b22", border="#30363d", text="#c9d1d9", key="#ffa657",
                 value="#a5d6ff", dots="#484f58", add="#3fb950", dele="#f85149", art="#c9d1d9",
                 bar="#21262d", head="#d2a8ff"),
    "light": dict(bg="#ffffff", panel="#f6f8fa", border="#d0d7de", text="#24292f", key="#953800",
                  value="#0a3069", dots="#afb8c1", add="#1a7f37", dele="#cf222e", art="#24292f",
                  bar="#eaeef2", head="#8250df"),
}

W = 62                       # characters per info line
FS, CW, LH = 14, 8.4, 17.6   # info font size, char width, line height
AFS, ACW, ALH = 6.9, 4.0, 7.6   # ascii font size, char width, line height
PAD, BAR = 22, 34


# ── Stats ─────────────────────────────────────────────────────────────────────
def api(path: str, token: str | None) -> object:
    import urllib.request
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"{USER}-profile-card"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"https://api.github.com{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch_stats(token: str | None) -> dict:
    user = api(f"/users/{USER}", token)
    repos, page = [], 1
    while True:
        batch = api(f"/users/{USER}/repos?type=owner&per_page=100&page={page}", token)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    repos = [r for r in repos if not r.get("fork")]

    commits = added = deleted = contributed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for r in repos:
            d = Path(tmp) / r["name"]
            url = f"https://github.com/{USER}/{r['name']}.git"          # public repos: no token needed
            if subprocess.run(["git", "clone", "-q", "--no-checkout", url, str(d)],
                              capture_output=True).returncode != 0:
                continue
            c, a, x = repo_stats(d, EMAILS | _noreply(d))
            commits, added, deleted, contributed = commits + c, added + a, deleted + x, contributed + (c > 0)
    return dict(repos=user["public_repos"], contributed=contributed,
                stars=sum(r["stargazers_count"] for r in repos), commits=commits,
                followers=user["followers"], added=added, deleted=deleted)


def _noreply(repo: Path) -> set[str]:
    """Web-UI commits use <id>+login@users.noreply.github.com."""
    out = subprocess.run(["git", "-C", str(repo), "log", "--format=%ae"], capture_output=True, text=True).stdout
    return {e.lower() for e in out.split() if e.lower().endswith(f"+{USER.lower()}@users.noreply.github.com")}


def uptime(today: date) -> str:
    months = (today.year - PROGRAM_START.year) * 12 + today.month - PROGRAM_START.month
    y, m = divmod(months, 12)
    return f"{y} year{'s' * (y != 1)}, {m} month{'s' * (m != 1)} of B.Tech"


# ── Rendering ─────────────────────────────────────────────────────────────────
def kv(key: str, value: str, width: int = W) -> list[tuple[str, str]]:
    head = f". {key}:"
    dots = width - len(head) - len(value) - 2
    return [("text", ". "), ("key", f"{key}:"), ("dots", " " + "." * max(dots, 1) + " "), ("value", value)]


def stats_rows(s: dict) -> list[list[tuple[str, str]]]:
    half = 32
    def pair(k1, v1, k2, v2, w1=half):
        left = kv(k1, v1, w1)
        right = kv(k2, v2, W - w1 - 1)
        right[0] = ("text", "")
        return left + [("text", " | ")] + right
    repos_val = f"{s['repos']} {{Contributed: {s['contributed']}}}"
    net = s["added"] - s["deleted"]
    loc_tail = f"{net:,} ( "
    loc_add, loc_del = f"{s['added']:,}++", f"{s['deleted']:,}--"
    used = len(". Lines of Code on GitHub:") + 2 + len(loc_tail) + len(loc_add) + 2 + len(loc_del) + 2
    return [
        pair("Repos", repos_val, "Stars", f"{s['stars']}"),
        pair("Commits", f"{s['commits']:,}", "Followers", "—" if s.get("followers") is None else f"{s['followers']:,}"),
        [("text", ". "), ("key", "Lines of Code on GitHub:"), ("dots", " " + "." * max(W - used, 1) + " "),
         ("value", loc_tail), ("add", loc_add), ("value", ", "), ("dele", loc_del), ("value", " )")],
    ]


def info_lines(s: dict, today: date) -> list[list[tuple[str, str]]]:
    login = "anushka@acharya"
    lines = [[("head", login), ("text", " " + "─" * (W - len(login) - 1))]]
    for item in PROFILE:
        if item[0] == "kv":
            if item[2] == "{email}" and not CONTACT_EMAIL:
                continue
            value = item[2].replace("{uptime}", uptime(today)).replace("{email}", CONTACT_EMAIL)
            lines.append(kv(item[1], value))
        elif item[0] == "gap":
            lines.append([("text", "")])
        elif item[0] == "sec":
            lines.append([("text", "")])
            lines.append([("text", f"- {item[1]} " + "─" * (W - len(item[1]) - 3))])
        elif item[0] == "stats":
            lines += stats_rows(s)
    return lines


# ── Animated portrait ─────────────────────────────────────────────────────────
# 1. Decrypt: each row flickers through scrambled glyphs, then resolves into the portrait.
# 2. Scanline: a soft band sweeps down the portrait forever.
# 3. Glitch: every few seconds a few rows jump sideways with an RGB split.
# Viewers with "reduce motion" enabled see the finished portrait with no animation.
SCRAMBLE = "!#$%&*+/<=>?@ABDEFGHJKMNPQRSUVWXZ\\^_~0123456789"
DECODE_START, DECODE_STEP = 0.15, 0.032          # seconds
GLITCH_ROWS = ((17, 20), (33, 35), (49, 52))     # row bands that glitch
PORTRAIT_CSS = """
.sg{animation:gone .01s linear forwards}
.s1{animation:fa .14s steps(1) infinite}.s2{animation:fb .14s steps(1) infinite}
@keyframes fa{50%{opacity:0}}@keyframes fb{0%{opacity:0}50%{opacity:1}}
@keyframes gone{to{opacity:0;visibility:hidden}}
.f{opacity:0;animation:show .35s ease-out forwards}
@keyframes show{0%{opacity:0;fill:HOT}35%{opacity:1;fill:HOT}100%{opacity:1}}
.scanl{animation:sweep 4.2s cubic-bezier(.45,0,.55,1) infinite both}
@keyframes sweep{from{transform:translateY(-60px)}to{transform:translateY(620px)}}
.gl{opacity:0;animation:glitch 7s steps(1) infinite}
@keyframes glitch{0%,90%{opacity:0;transform:none}91%{opacity:.9;transform:translateX(5px)}
93%{opacity:.9;transform:translateX(-4px)}95%{opacity:.7;transform:translateX(2px)}96%,100%{opacity:0;transform:none}}
@media (prefers-reduced-motion:reduce){.sg,.scanl,.gl{display:none}.f{opacity:1;animation:none}}
""".replace("\n", "")


def _scramble(row: str, seed: int) -> str:
    import random
    rnd = random.Random(seed)
    return "".join(" " if ch == " " else rnd.choice(SCRAMBLE) for ch in row)


def portrait(rows: list[str], t: dict, ay: float) -> list[str]:
    def line(text: str, i: int, cls: str = "", extra: str = "", dx: float = 0) -> str:
        return (f'<text x="{PAD + dx:.1f}" y="{ay + (i + 0.8) * ALH:.1f}" textLength="{len(text) * ACW:.1f}" '
                f'lengthAdjust="spacingAndGlyphs" xml:space="preserve"{cls}{extra}>{escape(text)}</text>')

    art_w = max(len(r) for r in rows) * ACW
    art_h = len(rows) * ALH
    end = DECODE_START + len(rows) * DECODE_STEP
    out = [f'<defs><clipPath id="artclip"><rect x="{PAD}" y="{ay:.1f}" width="{art_w:.1f}" height="{art_h:.1f}"/></clipPath>'
           f'<linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t["value"]}" stop-opacity="0"/>'
           f'<stop offset=".5" stop-color="{t["value"]}" stop-opacity=".22"/><stop offset="1" stop-color="{t["value"]}" stop-opacity="0"/>'
           f'</linearGradient></defs>',
           f'<g fill="{t["art"]}" font-size="{AFS}" font-weight="700">']
    for i, row in enumerate(rows):
        if not row.strip():
            continue
        at = DECODE_START + i * DECODE_STEP
        out.append(f'<g class="sg" style="animation-delay:{at:.2f}s" fill="{t["value"]}" opacity=".75">'
                   + line(_scramble(row, i), i, ' class="s1"') + line(_scramble(row, i + 1000), i, ' class="s2"') + "</g>")
        out.append(line(row, i, ' class="f"', f' style="animation-delay:{at:.2f}s"'))
    out.append("</g>")
    # Glitch bands (RGB split) — hidden except for a brief moment every cycle.
    for k, (a, b) in enumerate(GLITCH_ROWS):
        delay = end + 1.5 + k * 2.1
        for color, dx in ((t["dele"], 3.0), (t["value"], -3.0)):
            out.append(f'<g class="gl" style="animation-delay:{delay:.2f}s" fill="{color}" font-size="{AFS}" font-weight="700">'
                       + "".join(line(rows[i], i, dx=dx) for i in range(a, min(b, len(rows))) if rows[i].strip()) + "</g>")
    out.append(f'<g clip-path="url(#artclip)"><rect class="scanl" style="animation-delay:{end:.2f}s" x="{PAD}" '
               f'y="{ay:.1f}" width="{art_w:.1f}" height="56" fill="url(#scan)"/></g>')
    return out


def svg(theme: str, ascii_rows: list[str], s: dict, today: date) -> str:
    t = THEMES[theme]
    info = info_lines(s, today)
    art_w = max(len(r) for r in ascii_rows) * ACW
    art_h = len(ascii_rows) * ALH
    info_h = len(info) * LH
    body_h = max(art_h, info_h)
    width = round(PAD + art_w + 34 + W * CW + PAD)
    height = round(BAR + PAD + body_h + PAD)
    ix = PAD + art_w + 34
    ay = BAR + PAD + (body_h - art_h) / 2
    iy = BAR + PAD + (body_h - info_h) / 2

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
           f'role="img" aria-label="Anushka Acharya — software engineering profile card">',
           "<title>anushka@acharya — neofetch</title>",
           "<style>",
           "text{font-family:ui-monospace,SFMono-Regular,'Cascadia Mono',Consolas,'DejaVu Sans Mono','Liberation Mono','Courier New',monospace;white-space:pre}",
           f".t{{fill:{t['text']}}}.k{{fill:{t['key']}}}.v{{fill:{t['value']}}}.d{{fill:{t['dots']}}}"
           f".a{{fill:{t['add']}}}.x{{fill:{t['dele']}}}.h{{fill:{t['head']};font-weight:700}}",
           ".ln{opacity:0;animation:in .45s ease-out forwards}",
           "@keyframes in{from{opacity:0;transform:translateX(-6px)}to{opacity:1;transform:none}}",
           ".cur{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}",
           PORTRAIT_CSS.replace("ACCENT", t["value"]).replace("HOT", t["head"]).replace("RED", t["dele"]),
           "</style>",
           f'<rect width="{width}" height="{height}" rx="12" fill="{t["panel"]}" stroke="{t["border"]}"/>',
           f'<path d="M0.5 12A11.5 11.5 0 0 1 12 0.5H{width - 12}A11.5 11.5 0 0 1 {width - 0.5} 12V{BAR}H0.5Z" fill="{t["bar"]}"/>',
           f'<line x1="0" y1="{BAR}" x2="{width}" y2="{BAR}" stroke="{t["border"]}"/>',
           f'<circle cx="20" cy="17" r="5.5" fill="#ff5f57"/><circle cx="38" cy="17" r="5.5" fill="#febc2e"/>'
           f'<circle cx="56" cy="17" r="5.5" fill="#28c840"/>',
           f'<text x="{width / 2}" y="21.5" font-size="12.5" text-anchor="middle" class="d">anushka@acharya: ~ — neofetch</text>',
           ]
    out += portrait(ascii_rows, t, ay)

    cls = {"text": "t", "key": "k", "value": "v", "dots": "d", "add": "a", "dele": "x", "head": "h"}
    for i, segs in enumerate(info):
        n = sum(len(x) for _, x in segs)
        if n == 0:
            continue
        spans = "".join(f'<tspan class="{cls[k]}">{escape(x)}</tspan>' for k, x in segs)
        extra = '<tspan class="h cur">▍</tspan>' if i == 0 else ""
        y = iy + (i + 0.78) * LH
        out.append(f'<text x="{ix:.1f}" y="{y:.1f}" font-size="{FS}" textLength="{n * CW:.1f}" '
                   f'lengthAdjust="spacingAndGlyphs" xml:space="preserve" class="ln" '
                   f'style="animation-delay:{0.25 + i * 0.05:.2f}s">{spans}</text>')
        if extra:
            out.append(f'<text x="{ix + (n + 0.4) * CW:.1f}" y="{y:.1f}" font-size="{FS}">{extra}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main() -> None:
    cache = ROOT / "stats.json"
    stats = json.loads(cache.read_text()) if cache.exists() else {}
    token = os.environ.get("GITHUB_TOKEN")
    if token or os.environ.get("REFRESH") == "1":
        try:
            fresh = fetch_stats(token)
            if not EMAILS or fresh["commits"] == 0:
                # Without AUTHOR_EMAILS no commits can be attributed: keep the last good
                # commit / line counts and only refresh repos, stars and followers.
                print("AUTHOR_EMAILS not set or no commits matched; keeping cached commit stats", file=sys.stderr)
                fresh = {**fresh, **{k: stats[k] for k in ("commits", "contributed", "added", "deleted")
                                     if stats.get(k)}}
            stats = fresh
            cache.write_text(json.dumps(stats, indent=2) + "\n")
        except Exception as e:  # keep the last good card rather than failing the build
            print("stats refresh failed, using cached values:", e, file=sys.stderr)
    today = date.today()
    for theme in ("dark", "light"):
        rows = (ROOT / "assets" / f"ascii_{theme}.txt").read_text().rstrip("\n").split("\n")
        (ROOT / f"{theme}_mode.svg").write_text(svg(theme, rows, stats, today), encoding="utf-8")
    print("built", stats)


if __name__ == "__main__":
    main()
