"""Check rendered chapter sources and interactions. Requires Playwright and Chromium."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import shutil
from threading import Thread
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from playwright.sync_api import expect, sync_playwright

COURSE = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        for key in ("href", "src"):
            if attrs.get(key):
                self.targets.append(attrs[key])


def check_local_links(site):
    pages = {}
    for path in site.glob("*.html"):
        links = PageLinks()
        links.feed(path.read_text(encoding="utf-8"))
        pages[path.resolve()] = links
    for path, links in pages.items():
        for link in links.targets:
            target = urlsplit(link)
            if target.scheme or target.netloc:
                continue
            destination = (path.parent / unquote(target.path)).resolve() if target.path else path
            assert destination.is_file(), (path.name, link)
            if target.fragment and destination in pages:
                assert unquote(target.fragment) in pages[destination].ids, (path.name, link)


def check(site):
    check_local_links(site)
    chapters = sorted((COURSE / "chapters").glob("*.md"))
    assert chapters
    for chapter in chapters:
        assert (site / chapter.with_suffix(".html").name).is_file()
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(site))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or shutil.which("chromium"))
                context = browser.new_context(reduced_motion="reduce", color_scheme="light")
                page = context.new_page()
                errors = []
                base = f"http://127.0.0.1:{server.server_port}/"
                context.route("https://**/*", lambda r: r.abort())
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("response", lambda r: errors.append(r.url) if r.url.startswith(base) and r.status >= 400 else None)
                for width in (320, 390, 1280):
                    page.set_viewport_size(dict(width=width, height=850))
                    for source in [None, *chapters]:
                        path = source.with_suffix(".html").name if source else "index.html"
                        page.goto(base + path)
                        expect(page.get_by_role("heading", level=1)).to_have_count(1)
                        expect(page.get_by_role("main")).to_have_count(1)
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (path, width)
                        if source:
                            original = re.findall(r"^```[^\n]*\n(.*?)^```$", source.read_text(), re.M | re.S)
                            rendered = page.locator("pre code").all_text_contents()
                            assert [s.rstrip("\n") for s in rendered] == [s.rstrip("\n") for s in original], path
                        else:
                            for chapter in chapters:
                                assert page.locator(f'a[href="{chapter.with_suffix(".html").name}"]').count()
                    print(f"Checked homepage, {len(chapters)} chapters and all code blocks at {width}px")
                first = chapters[0].with_suffix(".html").name
                page.goto(base + first)
                page.locator("#appearance").select_option("dark")
                mark = page.locator("#mark-complete")
                mark.focus()
                page.keyboard.press("Space")
                expect(mark).to_have_attribute("aria-pressed", "true")
                for chapter in chapters[1:]:
                    target = chapter.with_suffix(".html").name
                    page.locator(f'.prevnext a[href="{target}"]').click()
                    expect(page).to_have_url(base + target)
                    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                    expect(mark).to_have_attribute("aria-pressed", "false")
                page.locator('.prevnext a[href="index.html#map"]').click()
                expect(page.locator("#done-count")).to_have_text("1")
                page.goto(base + "index.html")
                expect(page.locator("#done-count")).to_have_text("1")
                page.goto(base + first)
                expect(mark).to_have_attribute("aria-pressed", "true")
                page.locator("#appearance").select_option("light")
                page.reload()
                expect(page.locator("html")).to_have_attribute("data-theme", "light")
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    check(parser.parse_args().site.resolve())
