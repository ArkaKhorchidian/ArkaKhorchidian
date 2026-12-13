"""Build the "Most used languages" card for the profile README.

Sums GitHub's per-repo language byte counts over the owner's public, non-fork
repositories and writes a light and a dark SVG. Runs daily from
.github/workflows/languages.yml; no third-party service involved.

env: GH_USER (required), GITHUB_TOKEN (optional, raises the API rate limit),
     EXCLUDE_LANGS / EXCLUDE_REPOS (comma-separated), TOP_N (default 8)
"""
import json
import os
import sys
import urllib.request
from html import escape

USER = os.environ["GH_USER"]
TOKEN = os.environ.get("GITHUB_TOKEN", "")
EXCLUDE_LANGS = {s.strip() for s in os.environ.get("EXCLUDE_LANGS", "").split(",") if s.strip()}
EXCLUDE_REPOS = {s.strip().lower() for s in os.environ.get("EXCLUDE_REPOS", "").split(",") if s.strip()}
TOP_N = int(os.environ.get("TOP_N", "8"))
OUT_DIR = os.environ.get("OUT_DIR", "assets")

# GitHub linguist colours for the languages likely to appear; others get a neutral grey.
COLORS = {
    "C++": "#f34b7d", "C": "#555555", "Python": "#3572A5", "Rust": "#dea584",
    "Jupyter Notebook": "#DA5B0B", "JavaScript": "#f1e05a", "TypeScript": "#3178c6",
    "Go": "#00ADD8", "Java": "#b07219", "Kotlin": "#A97BFF", "Swift": "#F05138",
    "Dart": "#00B4AB", "Shell": "#89e051", "CMake": "#DA3434", "Makefile": "#427819",
    "HTML": "#e34c26", "CSS": "#663399", "SCSS": "#c6538c", "Verilog": "#b2b7f8",
    "SystemVerilog": "#DAE1C2", "VHDL": "#adb2cb", "Tcl": "#e4cc98", "MATLAB": "#e16737",
    "R": "#198CE7", "Julia": "#a270ba", "Cuda": "#3A4E3A", "Assembly": "#6E4C13",
    "Objective-C": "#438eff", "Ruby": "#701516", "PHP": "#4F5D95", "Lua": "#000080",
    "Dockerfile": "#384d54", "PowerShell": "#012456", "Batchfile": "#C1F12E",
    "TeX": "#3D6117", "Svelte": "#ff3e00", "Vue": "#41b883", "Zig": "#ec915c",
    "Haskell": "#5e5086", "OCaml": "#ef7a08", "Scala": "#c22d40", "Perl": "#0298c3",
    "C#": "#178600", "Nix": "#7e7eff", "Starlark": "#76d275", "Cython": "#fedf5b",
}
OTHER = "#8b949e"


def api(path):
    req = urllib.request.Request(f"https://api.github.com{path}")
    req.add_header("Accept", "application/vnd.github+json")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def collect():
    totals, page = {}, 1
    while True:
        repos = api(f"/users/{USER}/repos?type=owner&per_page=100&page={page}")
        if not repos:
            break
        for repo in repos:
            if repo["fork"] or repo["name"].lower() in EXCLUDE_REPOS:
                continue
            for lang, n in api(f"/repos/{USER}/{repo['name']}/languages").items():
                if lang not in EXCLUDE_LANGS:
                    totals[lang] = totals.get(lang, 0) + n
        page += 1
    return totals


def shares(totals):
    total = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    rows = [(name, 100 * n / total, COLORS.get(name, OTHER)) for name, n in ranked[:TOP_N]]
    rest = sum(n for _, n in ranked[TOP_N:])
    if rest:
        rows.append(("Other", 100 * rest / total, OTHER))
    return rows


def svg(rows, dark):
    fg, sub, bg, border = (
        ("#e6edf3", "#8b949e", "#0d1117", "#30363d") if dark else ("#1f2328", "#59636e", "#ffffff", "#d1d9e0")
    )
    width, pad, bar_y, bar_h = 480, 24, 58, 10
    cols, row_h = 2, 26
    legend_y = bar_y + bar_h + 32
    height = legend_y + ((len(rows) + cols - 1) // cols) * row_h + 10
    font = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="Most used languages">',
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" fill="{bg}" stroke="{border}"/>',
        f'<text x="{pad}" y="36" font-family="{font}" font-size="16" font-weight="600" fill="{fg}">Most used languages</text>',
        f'<clipPath id="bar"><rect x="{pad}" y="{bar_y}" width="{width - 2 * pad}" height="{bar_h}" rx="5"/></clipPath>',
        '<g clip-path="url(#bar)">',
    ]
    x, span = float(pad), width - 2 * pad
    for name, pct, color in rows:
        w = span * pct / 100
        out.append(f'<rect x="{x:.2f}" y="{bar_y}" width="{w + 0.5:.2f}" height="{bar_h}" fill="{color}"/>')
        x += w
    out.append("</g>")
    col_w = (width - 2 * pad) / cols
    for i, (name, pct, color) in enumerate(rows):
        cx = pad + (i % cols) * col_w
        cy = legend_y + (i // cols) * row_h
        out.append(f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{color}"/>')
        out.append(
            f'<text x="{cx + 16}" y="{cy}" font-family="{font}" font-size="13" fill="{fg}">{escape(name)}'
            f'<tspan fill="{sub}"> {pct:.1f}%</tspan></text>'
        )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    if len(sys.argv) > 1:  # local preview: python languages.py sample.json
        totals = json.load(open(sys.argv[1]))
    else:
        totals = collect()
    rows = shares(totals)
    os.makedirs(OUT_DIR, exist_ok=True)
    for dark in (False, True):
        path = os.path.join(OUT_DIR, f"languages-{'dark' if dark else 'light'}.svg")
        with open(path, "w") as f:
            f.write(svg(rows, dark))
    for name, pct, _ in rows:
        print(f"{name:20s} {pct:5.1f}%")


if __name__ == "__main__":
    main()
