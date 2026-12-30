#!/usr/bin/env python3
"""Fill README.gtpl placeholders with live GitHub data and write README.md.

Standard library only. Uses GH_TOKEN (or GITHUB_TOKEN) if set; works unauthenticated at a lower rate limit.
Only public data is ever written: repositories come from the public repo list, and pull
requests are searched with `is:public`, so private repositories never appear even when the
token can see them.

Usage: render-readme.py README.gtpl README.md
"""

import json
import os
import sys
import urllib.parse
import urllib.request

USER = os.environ.get("PROFILE_USER", "riegojerey")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
LIMIT = 5
# Repos never listed under Active projects (the profile repo itself).
SKIP_REPOS = {USER.lower()}
# Better one-liners for repos whose GitHub description is a URL or a paragraph.
DESCRIPTIONS = {
    "Homepage": "My portfolio site: Next.js static export on GitHub Pages",
}
MAX_DESC = 90


def short(desc):
    """First sentence, cut at a word boundary so the two-column table stays even."""
    desc = " ".join(desc.split())
    first = desc.split(". ")[0].rstrip(".")
    if len(first) <= MAX_DESC:
        return first
    return first[:MAX_DESC].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def get(path):
    req = urllib.request.Request(f"https://api.github.com{path}", headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-readme",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def md(text):
    """Escape characters that would break a Markdown list line."""
    return " ".join(text.split()).replace("[", "\\[").replace("]", "\\]").replace("|", "\\|")


def active_projects():
    repos = get(f"/users/{USER}/repos?type=owner&sort=pushed&per_page=100")
    rows = []
    for r in repos:
        if r["private"] or r["fork"] or r["archived"] or r["name"].lower() in SKIP_REPOS:
            continue
        desc = DESCRIPTIONS.get(r["name"]) or (r.get("description") or "").strip()
        if not desc:  # a bare repo name tells a reader nothing
            continue
        rows.append(f"- [{r['name']}]({r['html_url']}) - {md(short(desc))}")
        if len(rows) == LIMIT:
            break
    return "\n".join(rows) or "- Nothing public this month."


def recent_pull_requests():
    q = urllib.parse.quote(f"is:pr author:{USER} is:public")
    items = get(f"/search/issues?q={q}&sort=created&order=desc&per_page=20")["items"]
    rows = []
    for pr in items:
        repo = pr["repository_url"].split("/repos/", 1)[1]
        rows.append(f"- [{md(pr['title'])}]({pr['html_url']}) on [{repo}](https://github.com/{repo})")
        if len(rows) == LIMIT:
            break
    return "\n".join(rows) or "- No public pull requests yet."


def main():
    src, dst = sys.argv[1], sys.argv[2]
    text = open(src, encoding="utf-8").read()
    for key, fn in (("ACTIVE_PROJECTS", active_projects), ("RECENT_PULL_REQUESTS", recent_pull_requests)):
        marker = "{{ " + key + " }}"
        if marker in text:
            text = text.replace(marker, fn())
    if "{{ " in text:
        sys.exit("Unfilled placeholder left in the template")
    open(dst, "w", encoding="utf-8").write(text)
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
