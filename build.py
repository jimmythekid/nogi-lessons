#!/usr/bin/env python3
"""Build the no-gi lessons site from Logseq pages.

Reads every page whose name starts with "No-Gi" from the Logseq graph and
writes a static, unlisted (noindex) HTML site into docs/ for GitHub Pages.
"""
import html
import re
import shutil
from pathlib import Path

GRAPH = Path.home() / "Documents/logseq_graphs/pages"
OUT = Path(__file__).parent / "docs"
INDEX_PAGE = "No-Gi Lesson Plans"
OVERVIEW_PAGE = "No-Gi Curriculum"
SITE_TITLE = "No-Gi Judo & BJJ"
SHOWN_PROPS = ["date", "dates", "block", "week"]


def page_name(path):
    return path.stem.replace("___", "/")


def slug(name):
    if name == INDEX_PAGE:
        return "index"
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def display(name):
    return name.split("/")[-1]


def parse(text):
    """Return (page properties, root block) for a Logseq markdown page."""
    props, root = {}, {"text": "", "children": []}
    lines = text.splitlines()
    i = 0
    while i < len(lines) and not re.match(r"^\t*-( |$)", lines[i]):
        m = re.match(r"^([\w.-]+):: ?(.*)$", lines[i])
        if m:
            props[m.group(1)] = m.group(2)
        i += 1
    stack = [(-1, root)]
    for line in lines[i:]:
        m = re.match(r"^(\t*)-(?: (.*))?$", line)
        if m:
            depth = len(m.group(1))
            node = {"text": m.group(2) or "", "children": []}
            while stack[-1][0] >= depth:
                stack.pop()
            stack[-1][1]["children"].append(node)
            stack.append((depth, node))
            continue
        cont = re.sub(r"^\t*  ?", "", line)
        if re.match(r"^[\w.-]+:: ", cont) or stack[-1][1] is root:
            continue
        stack[-1][1]["text"] += "\n" + cont
    return props, root


class Site:
    def __init__(self, pages):
        self.pages = pages  # name -> (props, root)

    def link(self, name):
        if name in self.pages:
            return f'<a href="{slug(name)}.html">{html.escape(display(name))}</a>'
        return html.escape(display(name))

    def inline(self, text):
        return self._inline(html.escape(text, quote=False))

    def _inline(self, s):
        pattern = re.compile(
            r"\[\[([^\]]+)\]\]"                        # [[Page]]
            r"|\[([^\]]+)\]\((https?://[^)\s]+)\)"     # [title](url)
            r"|\{\{video (https?://[^}\s]+)\}\}"       # {{video url}}
            r"|(https?://[^\s<]+)"                     # bare url
            r"|\*\*(.+?)\*\*"                          # **bold**
        )

        def sub(m):
            if m.group(1):
                return self.link(html.unescape(m.group(1)))
            if m.group(2):
                return f'<a href="{m.group(3)}" target="_blank" rel="noopener">{m.group(2)}</a>'
            url = m.group(4) or m.group(5)
            if url:
                trail = ""
                while url[-1] in ".,;:)":
                    trail = url[-1] + trail
                    url = url[:-1]
                label = re.sub(r"^https?://(www\.)?", "", url)
                if "youtu" in url:
                    label = "▶ " + label
                return f'<a href="{url}" target="_blank" rel="noopener">{label}</a>{trail}'
            return f"<strong>{self._inline(m.group(6))}</strong>"

        return pattern.sub(sub, s)

    def table(self, text):
        rows = [r.strip().strip("|").split("|") for r in text.strip().splitlines()]
        rows = [r for r in rows if not all(re.fullmatch(r"\s*-+\s*", c) for c in r)]
        head, body = rows[0], rows[1:]
        out = ["<div class=\"table\"><table><thead><tr>"]
        out += [f"<th>{self.inline(c.strip())}</th>" for c in head]
        out.append("</tr></thead><tbody>")
        for r in body:
            out.append("<tr>" + "".join(f"<td>{self.inline(c.strip())}</td>" for c in r) + "</tr>")
        out.append("</tbody></table></div>")
        return "".join(out)

    def meta(self, props):
        parts = [self.inline(props[k]) for k in SHOWN_PROPS if props.get(k)]
        return f'<p class="meta">{" · ".join(parts)}</p>' if parts else ""

    def blocks(self, children):
        out, items = [], []

        def flush():
            if items:
                out.append("<ul>" + "".join(items) + "</ul>")
                items.clear()

        for c in children:
            text = c["text"].strip()
            kids = c["children"]
            if not text and not any(k["text"].strip() or k["children"] for k in kids):
                continue
            heading = re.match(r"^(#{1,6}) (.*)", text)
            embed = re.match(r"^\{\{embed \[\[([^\]]+)\]\]\}\}$", text)
            if heading:
                if kids and not any(k["text"].strip() or k["children"] for k in kids):
                    continue  # empty section, e.g. "Notes after class"
                flush()
                level = len(heading.group(1))
                out.append(f"<h{level}>{self.inline(heading.group(2))}</h{level}>")
                out.append(self.blocks(kids))
            elif embed:
                flush()
                name = embed.group(1)
                if name in self.pages:
                    props, root = self.pages[name]
                    out.append(f'<section class="embed"><p class="embed-title">{self.link(name)}</p>'
                               f"{self.meta(props)}{self.blocks(root['children'])}</section>")
            elif text.startswith("|"):
                flush()
                out.append(self.table(text))
            else:
                body = "<br>".join(self.inline(l) for l in text.split("\n"))
                items.append(f"<li>{body}{self.blocks(kids)}</li>")
        flush()
        return "".join(out)

    def render(self, name):
        props, root = self.pages[name]
        title = SITE_TITLE if name == INDEX_PAGE else display(name)
        return TEMPLATE.format(
            title=html.escape(title),
            site=html.escape(SITE_TITLE),
            overview=f"{slug(OVERVIEW_PAGE)}.html",
            h1=html.escape(display(name) if name != INDEX_PAGE else SITE_TITLE),
            meta=self.meta(props),
            body=self.blocks(root["children"]),
        )


TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{title}</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<header><nav><a class="brand" href="index.html">{site}</a><a href="index.html">Home</a><a href="{overview}">Curriculum</a></nav></header>
<main>
<h1>{h1}</h1>
{meta}
{body}
</main>
</body>
</html>
"""

CSS = """:root{--bg:#fbfaf7;--fg:#1d1d1b;--muted:#6b6a66;--accent:#b3261e;--line:#e4e1da;--card:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--fg:#ecebe6;--muted:#9c9a94;--accent:#ef6b5f;--line:#2e2d2a;--card:#1c1c1a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
header{border-bottom:1px solid var(--line);background:var(--card);position:sticky;top:0}
nav{max-width:860px;margin:0 auto;padding:12px 16px;display:flex;gap:18px;align-items:center;flex-wrap:wrap}
nav a{color:var(--muted);text-decoration:none;font-size:15px}
nav .brand{color:var(--fg);font-weight:700;margin-right:auto}
main{max-width:860px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:28px;line-height:1.2;margin:8px 0 4px}
h2{font-size:21px;margin:32px 0 8px;padding-top:12px;border-top:1px solid var(--line)}
h3{font-size:17px;margin:20px 0 6px}
.meta{color:var(--muted);margin:0 0 16px}
a{color:var(--accent);overflow-wrap:anywhere}
ul{padding-left:20px;margin:4px 0}
li{margin:3px 0}
.embed{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:4px 16px 12px;margin:12px 0}
.embed-title{font-weight:700;font-size:18px;margin:12px 0 2px}
.embed h2{font-size:17px;border:0;margin-top:16px;padding:0}
.embed h3{font-size:15px}
.table{overflow-x:auto;margin:12px 0}
table{border-collapse:collapse;width:100%;font-size:14px;background:var(--card)}
th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{background:var(--bg)}
"""


def main():
    pages = {}
    for path in sorted(GRAPH.glob("No-Gi*.md")):
        pages[page_name(path)] = parse(path.read_text(encoding="utf-8"))
    site = Site(pages)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    for name in pages:
        (OUT / f"{slug(name)}.html").write_text(site.render(name), encoding="utf-8")
    (OUT / "style.css").write_text(CSS, encoding="utf-8")
    (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Built {len(pages)} pages into {OUT}")


if __name__ == "__main__":
    main()
