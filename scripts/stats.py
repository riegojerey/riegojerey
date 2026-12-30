#!/usr/bin/env python3
"""Generate the GitHub profile stat cards (SVG) for this README.

Runs in GitHub Actions once a day (see .github/workflows/stats.yml). Standard library only.
Reads GITHUB_TOKEN (or STATS_TOKEN) and STATS_USER from the environment and writes
assets/{overview,languages,activity}-{light,dark}.svg.

Rules:
- Only public data is used for languages (public, non-fork repos you own).
- Contribution totals come from GitHub's contribution calendar, so private work is counted
  only if "Include private contributions on my profile" is on in your GitHub settings.
- A metric that is zero is left out instead of being shown as 0.
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

USER = os.environ.get("STATS_USER", "riegojerey")
TOKEN = os.environ.get("STATS_TOKEN") or os.environ.get("GITHUB_TOKEN")
OUT = Path(__file__).resolve().parent.parent / "assets"

FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"

THEMES = {
    "light": {
        "bg": "#ffffff", "border": "#d1d9e0", "text": "#1f2328", "muted": "#59636e",
        "accent": "#1d4ed8", "track": "#eef1f4",
        "levels": ["#eef1f4", "#c7d7f5", "#8fb0ec", "#4a7ddf", "#1d4ed8"],
    },
    "dark": {
        "bg": "#0d1117", "border": "#3d444d", "text": "#e6edf3", "muted": "#9198a1",
        "accent": "#79a6ff", "track": "#1c2129",
        "levels": ["#1c2129", "#1e3a6e", "#2b5cb8", "#4f86ef", "#93b8ff"],
    },
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

LEVEL_INDEX = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

# Not languages anyone hires for; they only add noise to the chart.
SKIP_LANGS = {"Dockerfile", "Makefile", "Batchfile", "Procfile", "Jinja"}


def fetch():
    if not TOKEN:
        sys.exit("Set GITHUB_TOKEN or STATS_TOKEN")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json",
                 "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        sys.exit(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]


def frame(w, h, t, body, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{escape(title)}">\n'
        f'<title>{escape(title)}</title>\n'
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="8" fill="{t["bg"]}" stroke="{t["border"]}"/>\n'
        f'<g font-family="{FONT}">\n{body}</g>\n</svg>\n'
    )


def fmt(n):
    return f"{n:,}"


def overview(u, t):
    c = u["contributionsCollection"]
    since = u["createdAt"][:4]
    rows = [
        ("Contributions, last 12 months", c["contributionCalendar"]["totalContributions"]),
        ("Commits", c["totalCommitContributions"]),
        ("Pull requests", c["totalPullRequestContributions"]),
        ("Code reviews", c["totalPullRequestReviewContributions"]),
        ("Repositories created", c["totalRepositoryContributions"]),
        ("Public repositories", u["repositories"]["totalCount"]),
    ]
    rows = [r for r in rows if r[1] > 0]
    w, top, step = 415, 74, 28
    h = top + step * len(rows) + 14
    body = (
        f'<text x="24" y="36" font-size="16" font-weight="600" fill="{t["text"]}">GitHub activity</text>\n'
        f'<text x="24" y="56" font-size="12" fill="{t["muted"]}">On GitHub since {since}</text>\n'
    )
    for i, (label, value) in enumerate(rows):
        y = top + step * i + 18
        body += (
            f'<text x="24" y="{y}" font-size="13" fill="{t["muted"]}">{escape(label)}</text>\n'
            f'<text x="{w - 24}" y="{y}" font-size="14" font-weight="600" text-anchor="end" '
            f'fill="{t["text"]}">{fmt(value)}</text>\n'
        )
    return frame(w, h, t, body, "GitHub activity"), h


def languages(u, t, height):
    totals = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            if name in SKIP_LANGS:
                continue
            prev = totals.get(name, (0, e["node"]["color"]))
            totals[name] = (prev[0] + e["size"], e["node"]["color"] or "#8b949e")
    top = sorted(totals.items(), key=lambda kv: kv[1][0], reverse=True)[:6]
    grand = sum(v[0] for _, v in top) or 1
    w = 415
    bar_x, bar_y, bar_w = 24, 74, w - 48
    body = (
        f'<text x="24" y="36" font-size="16" font-weight="600" fill="{t["text"]}">Languages</text>\n'
        f'<text x="24" y="56" font-size="12" fill="{t["muted"]}">By code size, public repositories</text>\n'
        f'<clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="8" rx="4"/></clipPath>\n'
        f'<g clip-path="url(#bar)">\n'
    )
    x = bar_x
    for name, (size, color) in top:
        seg = bar_w * size / grand
        body += f'<rect x="{x:.2f}" y="{bar_y}" width="{seg + 0.5:.2f}" height="8" fill="{color}"/>\n'
        x += seg
    body += "</g>\n"
    for i, (name, (size, color)) in enumerate(top):
        col, row = i % 2, i // 2
        cx = 24 + col * ((w - 48) / 2)
        cy = bar_y + 40 + row * 28
        pct = 100 * size / grand
        body += (
            f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{color}"/>\n'
            f'<text x="{cx + 18}" y="{cy}" font-size="13" fill="{t["text"]}">{escape(name)}</text>\n'
            f'<text x="{cx + (w - 48) / 2 - 16}" y="{cy}" font-size="13" text-anchor="end" '
            f'fill="{t["muted"]}">{pct:.1f}%</text>\n'
        )
    return frame(w, height, t, body, "Languages")


def activity(u, t):
    cal = u["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    cell, gap = 11, 3
    w, top = 830, 66  # same total width as the two cards above it
    left = w - 24 - (len(weeks) * (cell + gap) - gap)
    h = top + 7 * (cell + gap) + 40
    body = (
        f'<text x="24" y="36" font-size="16" font-weight="600" fill="{t["text"]}">Contributions</text>\n'
        f'<text x="{w - 24}" y="36" font-size="12" text-anchor="end" fill="{t["muted"]}">'
        f'{fmt(cal["totalContributions"])} in the last 12 months</text>\n'
    )
    for d, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        body += (f'<text x="{left - 8}" y="{top + d * (cell + gap) + 9}" font-size="10" text-anchor="end" '
                 f'fill="{t["muted"]}">{label}</text>\n')
    last_month = None
    for wi, week in enumerate(weeks):
        x = left + wi * (cell + gap)
        first = week["contributionDays"][0]["date"]
        month = first[5:7]
        if month != last_month and wi < len(weeks) - 2:
            if last_month is not None or int(first[8:10]) <= 7:
                name = datetime.strptime(first, "%Y-%m-%d").strftime("%b")
                body += f'<text x="{x}" y="{top - 8}" font-size="10" fill="{t["muted"]}">{name}</text>\n'
            last_month = month
        for day in week["contributionDays"]:
            dow = datetime.strptime(day["date"], "%Y-%m-%d").weekday()  # Mon=0
            row = (dow + 1) % 7  # Sun first, like GitHub
            color = t["levels"][LEVEL_INDEX[day["contributionLevel"]]]
            n = day["contributionCount"]
            body += (f'<rect x="{x}" y="{top + row * (cell + gap)}" width="{cell}" height="{cell}" rx="2" '
                     f'fill="{color}"><title>{day["date"]}: {n} contribution{"s" if n != 1 else ""}</title></rect>\n')
    ly = h - 20
    lx = w - 24 - (5 * (cell + gap)) - 34
    body += f'<text x="{lx - 8}" y="{ly + 9}" font-size="10" text-anchor="end" fill="{t["muted"]}">Less</text>\n'
    for i, color in enumerate(t["levels"]):
        body += f'<rect x="{lx + i * (cell + gap)}" y="{ly}" width="{cell}" height="{cell}" rx="2" fill="{color}"/>\n'
    body += (f'<text x="{lx + 5 * (cell + gap) + 4}" y="{ly + 9}" font-size="10" fill="{t["muted"]}">More</text>\n'
             f'<text x="24" y="{ly + 9}" font-size="10" fill="{t["muted"]}">Updated '
             f'{datetime.now(timezone.utc):%d %b %Y}</text>\n')
    return frame(w, h, t, body, "Contributions in the last 12 months")


def main():
    u = fetch()
    OUT.mkdir(exist_ok=True)
    for name, t in THEMES.items():
        ov, h = overview(u, t)
        (OUT / f"overview-{name}.svg").write_text(ov)
        (OUT / f"languages-{name}.svg").write_text(languages(u, t, h))
        (OUT / f"activity-{name}.svg").write_text(activity(u, t))
    c = u["contributionsCollection"]
    print(f"{USER}: {c['contributionCalendar']['totalContributions']} contributions, "
          f"{c['totalCommitContributions']} commits, restricted {c['restrictedContributionsCount']}, "
          f"{u['repositories']['totalCount']} public repos")


if __name__ == "__main__":
    main()
