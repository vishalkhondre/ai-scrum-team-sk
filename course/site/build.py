"""Render the AI Scrum Team course. Usage: python course/site/build.py OUTPUT_DIRECTORY."""
import argparse
import re
import shutil
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

import markdown

SITE = Path(__file__).resolve().parent
COURSE = SITE.parent
TITLE = "Build an AI Scrum Team, Test-First"
REPO = "https://github.com/vishalkhondre/ai-scrum-team-sk"
OUTCOMES = [
    "Read the scope brief and check who acted before approval.",
    "Pass a typed brief from the Product Owner to the Business Analyst.",
    "Pause, revise and resume a scope decision.",
    "Tie each acceptance criterion to a test.",
    "Run the tests and send a failure back for repair.",
    "Review the evidence and record a release decision.",
]


def inventory():
    chapters = []
    readme = (COURSE / "README.md").read_text()
    for number, label in re.findall(r"^(\d+)\. (.+)$", readme, re.M):
        link = re.fullmatch(r"\[(.+?)\]\((chapters/[^)]+\.md)\)", label)
        if link:
            name, source = link.groups()
            path = COURSE / source
            if not path.is_file():
                raise FileNotFoundError(path)
        else:
            name, marker, _ = label.partition(" · planned")
            if not marker:
                raise ValueError(f"Invalid chapter listing: {label}")
            path = None
        chapters.append((int(number), name, path))
    if [num for num, _, _ in chapters] != list(range(1, len(OUTCOMES) + 1)):
        raise ValueError("Expected the six numbered chapters in course/README.md")
    return chapters


def frame(title, description, main, topic=False):
    brand = '<img class="brand-mark" src="favicon.svg" width="20" height="20" alt="">'
    return f'''<!doctype html>
<html lang="en" data-course="ai-scrum-team-sk" data-theme="light"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><meta name="description" content="{escape(description, quote=True)}">
<link rel="icon" href="favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="assets/style.css"><link rel="stylesheet" href="assets/course.css">
</head><body class="{'topic' if topic else 'home'}"><a class="skip" href="#content">Skip to content</a>
{'<div class="progress" aria-hidden="true"><span></span></div>' if topic else ''}
<header class="topbar"><div class="topbar-inner"><a class="brand" href="index.html">{brand}AI Scrum Team</a>
<nav class="tabs" aria-label="Sections"><a href="index.html#map">Map</a><a href="index.html#chapters">Chapters</a><a href="{REPO}/tree/68e23045a24904dd4e96a7d11312eb9561120c14">Project code</a></nav></div></header>
{main}
<footer class="footer"><div class="footer-inner"><p class="footer-small"><b>{TITLE}</b> · Vishal Khondre</p>
<label>Appearance <select id="appearance"><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></label></div></footer>
<script src="assets/app.js"></script><script src="assets/course.js"></script></body></html>'''


def chapter_link(chapter, current=None):
    _, title, path = chapter
    if not path:
        return f'<span class="planned">{escape(title)} · Planned</span>'
    selected = ' aria-current="page"' if path == current else ''
    return f'<a href="{path.stem}.html" data-chapter="{path.stem}"{selected}>{escape(title)}</a>'


def home(chapters):
    bands = []
    for first, label, color in [(0, "Agree on the work", "#D29A3A"), (3, "Build and check the feature", "#4C66E6")]:
        items = ''.join(f'<li><span class="n">{n:02}</span>{chapter_link(chapters[n-1])}<span class="what">{escape(OUTCOMES[n-1])}</span></li>'
                        for n, _, _ in chapters[first:first+3])
        bands.append(f'<div class="cat-band" style="--c:{color}"><h3>{label}</h3><ol class="route" start="{first+1}">{items}</ol></div>')
    ready = sum(bool(path) for _, _, path in chapters)
    return frame(TITLE, OUTCOMES[0], f'''<main id="content"><div class="wrap">
<section class="hero"><span class="kicker"><span class="dot"></span>Python · Microsoft Agent Framework</span>
<h1>Build an AI Scrum Team, <span class="grad">Test-First</span></h1>
<p class="lede">Take a grocery discount from a written requirement to a tested feature. Inspect what each role produces, then decide whether the team is ready to build or release.</p>
<div class="hero-actions"><a class="btn primary" href="{chapters[0][2].stem}.html">Start with chapter 1</a><a class="btn" href="#map">Explore the course map</a></div>
<div class="stats"><div class="stat"><b>{ready} of {len(chapters)}</b><span>chapters available</span></div><div class="stat"><b id="done-count">0</b><span>chapters completed in this browser</span></div></div></section>
<section id="map" class="section"><div class="section-head"><h2>The course map</h2><p>Use one checkout with Git, Bash and Python 3.12 throughout. Chapters 1–4 run without Docker. For chapters 5–6, use Docker with Linux containers. Setup downloads the project and dependencies. All six chapters use scripted roles and need no model key.</p></div>
<div id="chapters">{''.join(bands)}</div></section></div></main>''')


def render_chapter(chapter, chapters):
    n, title, path = chapter
    _, meta, body = path.read_text().split('\n\n', 2)
    engine = markdown.Markdown(extensions=["fenced_code", "tables", "toc"])
    article = engine.convert(body)
    destinations = {c[2].resolve(): c[2].stem + ".html" for c in chapters if c[2]}
    destinations[(COURSE / "README.md").resolve()] = "index.html#map"

    def rewrite(match):
        target = urlsplit(match[1])
        if target.scheme or target.netloc or not target.path.endswith('.md'):
            return match[0]
        url = destinations[(path.parent / target.path).resolve()]
        if target.fragment:
            url = url.split('#')[0] + '#' + target.fragment
        return f'href="{url}"'

    article = re.sub(r'href="([^"]+)"', rewrite, article)
    sidebar = ''.join(f'<li><span class="n">{c[0]:02}</span> {chapter_link(c, path)}</li>' for c in chapters)
    toc = ''.join(f'<li><a href="#{h["id"]}">{escape(h["name"])}</a></li>' for h in engine.toc_tokens if h['level'] == 2)
    prev = chapters[n-2] if n > 1 else None
    following = chapters[n] if n < len(chapters) and chapters[n][2] else None
    def nav(c, name):
        return (f'<a class="pn" href="{c[2].stem}.html"><span><small>{name} · Chapter {c[0]}</small>{escape(c[1])}</span></a>'
                if c else '<a class="pn" href="index.html#map">Course map</a>')
    return frame(f'{title} · {TITLE}', OUTCOMES[n-1], f'''<main id="content" class="topic-main"><div class="wrap topic-grid has-side">
<nav class="sidenav" aria-label="Chapters"><div class="sidenav-inner"><div class="side-title">Course chapters</div><ol class="side-chapters">{sidebar}</ol></div></nav>
<article class="prose" data-chapter="{path.stem}"><nav class="crumbs" aria-label="Breadcrumb"><a href="index.html">AI Scrum Team</a></nav>
<div class="chapter-meta"><span>Chapter {n} of {len(chapters)}</span><span>{escape(meta.strip('*').split(' · ')[-1])}</span></div>
<h1>{escape(title)}</h1>{article}
<div class="complete"><button class="btn" type="button" id="mark-complete" aria-pressed="false" data-chapter="{path.stem}"><span>Mark chapter as complete</span></button></div>
<nav class="prevnext" aria-label="Chapter navigation">{nav(prev, 'Previous') if prev else ''}{nav(following, 'Next')}</nav></article>
<aside class="onpage" aria-label="On this page"><div class="onpage-inner"><div class="onpage-title">On this page</div><ul>{toc}</ul></div></aside>
</div></main>''', topic=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output
    chapters = inventory()
    pages = {"index.html": home(chapters)}
    for chapter in chapters:
        if chapter[2]:
            pages[chapter[2].stem + ".html"] = render_chapter(chapter, chapters)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SITE / "assets", out / "assets", dirs_exist_ok=True)
    shutil.copyfile(SITE / "favicon.svg", out / "favicon.svg")
    for name, page in pages.items():
        (out / name).write_text(page, encoding="utf-8")
    (out / ".nojekyll").touch()


if __name__ == "__main__":
    main()
