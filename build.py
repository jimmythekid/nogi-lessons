#!/usr/bin/env python3
"""Build the no-gi lessons site from Logseq pages.

Reads every page whose name starts with "No-Gi" from the Logseq graph and
writes a static, unlisted (noindex) HTML site into docs/ for GitHub Pages.
"""
import html
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

GRAPH = Path.home() / "Documents/logseq_graphs/pages"
GRAPH_ASSETS = GRAPH.parent / "assets"
OUT = Path(__file__).parent / "docs"
ASSETS = Path(__file__).parent / "assets"
INDEX_PAGE = "No-Gi Lesson Plans"
OVERVIEW_PAGE = "No-Gi Curriculum"
SITE_TITLE = "No-Gi Judo & BJJ"
CUSTOM_DOMAIN = "grappling.category-theory.com"
SCHOOL = "10th Planet Oakland"
PASSWORD_FILE = Path.home() / ".config/nogi-lessons/site-password"
VERSION = str(int(time.time()))  # appended to internal links so browsers never reuse stale pages
SHOWN_PROPS = ["date", "dates", "block", "week"]
LEGLOCK_PAGE = "No-Gi Reference/Leg Lock Positions"
SLUG_OVERRIDES = {LEGLOCK_PAGE: "leg-lock-positions"}


def page_name(path):
    return path.stem.replace("___", "/")


def slug(name):
    if name == INDEX_PAGE:
        return "index"
    if name in SLUG_OVERRIDES:
        return SLUG_OVERRIDES[name]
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
        self.assets = set()  # graph asset paths referenced by pages

    def link(self, name):
        if name in self.pages:
            return f'<a href="{slug(name)}.html?v={VERSION}">{html.escape(display(name))}</a>'
        return html.escape(display(name))

    def inline(self, text):
        return self._inline(html.escape(text, quote=False))

    def _inline(self, s):
        pattern = re.compile(
            r"!\[([^\]]*)\]\(\.\./assets/([^)]+)\)"   # ![alt](../assets/x.jpg)
            r"|\[([^\]]+)\]\(\.\./assets/([^)]+)\)"   # [text](../assets/x.pdf)
            r"|\[\[([^\]]+)\]\]"                       # [[Page]]
            r"|\[([^\]]+)\]\((https?://[^)\s]+)\)"     # [title](url)
            r"|\{\{video (https?://[^}\s]+)\}\}"       # {{video url}}
            r"|(https?://[^\s<]+)"                     # bare url
            r"|\*\*(.+?)\*\*"                          # **bold**
            r"|(?<![*\w])\*([^*\n]+)\*(?!\*)"           # *italic*
        )

        def sub(m):
            if m.group(2):
                self.assets.add(html.unescape(m.group(2)))
                return f'<img src="assets/{m.group(2)}" alt="{m.group(1)}" loading="lazy">'
            if m.group(4):
                self.assets.add(html.unescape(m.group(4)))
                return f'<a href="assets/{m.group(4)}" download>{m.group(3)}</a>'
            if m.group(5):
                return self.link(html.unescape(m.group(5)))
            if m.group(6):
                return f'<a href="{m.group(7)}" target="_blank" rel="noopener">{m.group(6)}</a>'
            url = m.group(8) or m.group(9)
            if url:
                trail = ""
                while url[-1] in ".,;:)":
                    trail = url[-1] + trail
                    url = url[:-1]
                label = re.sub(r"^https?://(www\.)?", "", url)
                if "youtu" in url:
                    label = "▶ " + label
                return f'<a href="{url}" target="_blank" rel="noopener">{label}</a>{trail}'
            if m.group(10):
                return f"<strong>{self._inline(m.group(10))}</strong>"
            return f"<em>{m.group(11)}</em>"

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
            elif re.fullmatch(r"!\[[^\]]*\]\([^)]+\)", text):
                flush()
                out.append(f'<figure>{self.inline(text)}</figure>')
            elif re.fullmatch(r"\[[^\]]+\]\(\.\./assets/[^)]+\.pdf\)", text):
                flush()
                out.append(f'<p class="download">{self.inline(text)}</p>')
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
            version=VERSION,
            school=html.escape(SCHOOL),
            hero=HERO.format(school=html.escape(SCHOOL)) if name == INDEX_PAGE else "",
            site=html.escape(SITE_TITLE),
            overview=f"{slug(OVERVIEW_PAGE)}.html?v={VERSION}",
            leglocks=f"{slug(LEGLOCK_PAGE)}.html?v={VERSION}",
            home=f"index.html?v={VERSION}",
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
<link rel="icon" href="icon.png">
<link rel="apple-touch-icon" href="icon.png">
<link rel="stylesheet" href="style.css?v={version}">
</head>
<body>
<header><nav><a class="brand" href="{home}"><span class="logo" role="img" aria-label="{school}"></span>{site}</a><a href="{home}">Home</a><a href="{overview}">Curriculum</a><a href="{leglocks}">Leg Locks</a></nav></header>
<main>
{hero}<h1>{h1}</h1>
{meta}
{body}
</main>
</body>
</html>
"""

HERO = """<div class="hero"><span class="logo" role="img" aria-label="{school}"></span></div>
"""

CSS = """/* Palette from the LX450 Monitor app (IZUMI badge): cream, tan, ink, sunset, forest, river */
:root{--bg:#f2e3bf;--card:#e8d4a3;--fg:#1f2e33;--muted:#4f5a55;--ink:#1f2e33;--on-ink:#f2e3bf;
--sunset:#e88238;--gold:#f2b84f;--forest:#405e3d;--river:#80a8ab;--link:#9c4a17;--line:#d4bd86}
@media (prefers-color-scheme:dark){:root{--bg:#1a2426;--card:#29383b;--fg:#f2e3bf;--muted:#b9b096;
--ink:#121a1c;--on-ink:#f2e3bf;--link:#f2b84f;--forest:#8fb38a;--line:#3a4a4d}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
header{background:var(--ink);position:sticky;top:0;z-index:1;border-bottom:4px solid transparent;
border-image:linear-gradient(90deg,var(--sunset),var(--gold) 55%,var(--river)) 1}
nav{max-width:860px;margin:0 auto;padding:12px 16px;display:flex;gap:18px;align-items:center;flex-wrap:wrap}
nav a{color:var(--on-ink);opacity:.8;text-decoration:none;font-size:14px;font-weight:700;letter-spacing:.08em;text-transform:uppercase}
nav a:hover{opacity:1;color:var(--gold)}
nav .brand{display:flex;align-items:center;gap:10px;opacity:1;margin-right:auto;font:800 16px/1 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;letter-spacing:.1em;color:var(--gold)}
.logo{display:block;flex:none;background:currentColor;-webkit-mask:url(logo.svg) center/contain no-repeat;mask:url(logo.svg) center/contain no-repeat}
nav .logo{width:42px;height:42px;color:var(--gold)}
.hero{display:flex;justify-content:center;margin:12px 0 8px}
.hero .logo{width:200px;height:200px;color:var(--fg)}
main{max-width:860px;margin:0 auto;padding:24px 16px 64px}
h1,h2,h3{font-family:ui-rounded,"SF Pro Rounded",system-ui,sans-serif;text-transform:uppercase;letter-spacing:.06em}
h1{font-size:26px;font-weight:800;line-height:1.2;margin:8px 0 4px}
h2{font-size:18px;font-weight:800;margin:32px 0 10px;padding:8px 12px;background:var(--ink);color:var(--on-ink);
border-left:6px solid var(--sunset);border-radius:6px}
h3{font-size:15px;font-weight:800;margin:20px 0 6px;color:var(--forest)}
.meta{color:var(--muted);margin:0 0 16px;font-weight:600}
.meta a{font-weight:700}
a{color:var(--link);overflow-wrap:anywhere;text-decoration-color:color-mix(in srgb,var(--link) 40%,transparent);text-underline-offset:2px}
a:hover{text-decoration-color:currentColor}
ul{padding-left:20px;margin:4px 0}
li{margin:3px 0}
li::marker{color:var(--sunset)}
strong{color:var(--fg)}
.embed{background:var(--card);border:1px solid var(--line);border-top:5px solid var(--forest);border-radius:10px;padding:4px 16px 12px;margin:14px 0}
.embed-title{font:800 17px/1.3 ui-rounded,"SF Pro Rounded",system-ui,sans-serif;text-transform:uppercase;letter-spacing:.06em;margin:12px 0 2px}
.embed h2{font-size:14px;background:none;color:var(--fg);border-left:4px solid var(--sunset);border-radius:0;padding:2px 8px;margin-top:14px}
.embed h3{font-size:13px}
.table{overflow-x:auto;margin:12px 0;border-radius:8px;border:1px solid var(--line)}
table{border-collapse:collapse;width:100%;font-size:14px;background:var(--card)}
th,td{border-bottom:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
th{background:var(--ink);color:var(--on-ink);font-size:12px;letter-spacing:.08em;text-transform:uppercase}
tr:last-child td{border-bottom:0}
td:first-child{font-weight:800;color:var(--link)}
@media (max-width:560px){nav{gap:12px;padding:10px 12px}nav a{font-size:12px;letter-spacing:.05em}nav .brand{font-size:13px;gap:8px}nav .logo{width:34px;height:34px}.hero .logo{width:150px;height:150px}h1{font-size:22px}h2{font-size:16px}}
figure{margin:6px 0 10px}
figure img{display:block;width:100%;height:auto;border-radius:10px;border:1px solid var(--line)}
.download{margin:14px 0 6px}
.download a{display:inline-block;background:var(--sunset);color:#1f2e33;font-weight:800;text-decoration:none;letter-spacing:.04em;padding:10px 16px;border-radius:8px;box-shadow:0 2px 0 var(--ink)}
.download a:hover{background:var(--gold)}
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
    for asset in ("logo.svg", "icon.png"):
        shutil.copy(ASSETS / asset, OUT / asset)
    for rel in sorted(site.assets):
        dest = OUT / "assets" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(GRAPH_ASSETS / rel, dest)
    (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    (OUT / "CNAME").write_text(CUSTOM_DOMAIN + "\n", encoding="utf-8")
    encrypt(sorted(OUT.glob("*.html")))
    print(f"Built and encrypted {len(pages)} pages into {OUT}")


def encrypt(files):
    """Password-protect every page with StatiCrypt. Fails closed: no password, no site."""
    if not PASSWORD_FILE.exists():
        shutil.rmtree(OUT)
        raise SystemExit(f"Missing {PASSWORD_FILE}; refusing to build an unprotected site.")
    env = dict(os.environ, STATICRYPT_PASSWORD=PASSWORD_FILE.read_text().strip())
    subprocess.run(
        ["npx", "staticrypt", *map(str, files), "-d", str(OUT), "--short", "--remember", "30",
         "--config", ".staticrypt.json",
         "--template-title", SITE_TITLE,
         "--template-instructions", f"Members only: {SCHOOL} no-gi judo & BJJ. Ask your coach for the password.",
         "--template-button", "Enter",
         "--template-placeholder", "Password",
         "--template-remember", "Remember me for 30 days",
         "--template-error", "Wrong password",
         "--template-color-primary", "#e88238",
         "--template-color-secondary", "#1f2e33"],
        cwd=Path(__file__).parent, env=env, check=True, stdout=subprocess.DEVNULL,
    )


if __name__ == "__main__":
    main()
