#!/usr/bin/env python3
"""Make the app's Help page (tracker/ble_tracker/page/help.html) from the docs a user needs.

Run it after changing one of them; tracker/tests/test_help.py fails while the page is out of date. It knows only
the Markdown those docs use: headings, paragraphs, lists, tables, fenced code, `code`, **bold** and links.
"""
import html
import re
from pathlib import Path

DOCS = Path(__file__).parent
OUT = DOCS.parent / "tracker" / "ble_tracker" / "page" / "help.html"
SOURCES = ["site_file.md", "app_messages.md", "heatmap_format.md", "recording_format.md"]
# Says more than the link would without the file it points at
REPLACE = {"[its docs](../tracker/DOCS.md#recording)": "the app's Documentation tab in Home Assistant"}
ITEM = re.compile(r"(- |\d+\. )")


def slug(text):
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


def inline(text, doc):
    """A link to another doc on the page, or to a heading, stays a link; any other becomes its text."""
    codes = []

    def keep(match):
        codes.append(f"<code>{html.escape(match[1], quote=False)}</code>")
        return f"\0{len(codes) - 1}\0"

    def link(match):
        label, target = match[1], match[2]
        name, _, heading = target.partition("#")
        if name and name not in SOURCES:
            return label
        anchor = "-".join(p for p in (Path(name or doc).stem, heading) if p)
        return f'<a href="#{anchor}">{label}</a>'

    text = html.escape(re.sub(r"`([^`]+)`", keep, text), quote=False)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"\0(\d+)\0", lambda m: codes[int(m[1])], text)


def convert(source, doc):
    for old, new in REPLACE.items():
        source = source.replace(old, new)
    stem, lines, out, i = Path(doc).stem, source.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            end = lines.index("```", i + 1)
            code = html.escape("\n".join(lines[i + 1:end]), quote=False)
            out.append(f"<pre><code>{code}</code></pre>")
            i = end + 1
        elif heading := re.match(r"(#+) (.*)", line):
            level = len(heading[1])
            anchor = stem if level == 1 else f"{stem}-{slug(heading[2])}"
            out.append(f'<h{level} id="{anchor}">{inline(heading[2], doc)}</h{level}>')
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([inline(c.strip(), doc) for c in lines[i].strip("|").split("|")])
                i += 1
            row = lambda cells, tag: "<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>"
            out.append("\n".join(["<table>", row(rows[0], "th")] + [row(r, "td") for r in rows[2:]] + ["</table>"]))
        elif first := ITEM.match(line):
            tag, items = "ul" if first[1] == "- " else "ol", []
            while i < len(lines) and lines[i].strip():
                if match := ITEM.match(lines[i]):
                    items.append(lines[i][match.end():])
                else:
                    items[-1] += " " + lines[i].strip()
                i += 1
            out.append("\n".join([f"<{tag}>"] + [f"<li>{inline(t, doc)}</li>" for t in items] + [f"</{tag}>"]))
        elif line.strip():
            words = []
            while i < len(lines) and lines[i].strip() and not re.match(r"(```|#|\||- |\d+\. )", lines[i]):
                words.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(words), doc)}</p>")
        else:
            i += 1
    return "\n".join(out)


def page():
    texts = {name: (DOCS / name).read_text() for name in SOURCES}
    contents = "\n".join(f'<li><a href="#{Path(n).stem}">{inline(t.split(chr(10))[0].lstrip("# "), n)}</a></li>'
                         for n, t in texts.items())
    body = "\n".join(f"<section>\n{convert(t, n)}\n</section>" for n, t in texts.items())
    return f"""<!doctype html>
<!-- Made by docs/make_app_help.py from the files in docs/: don't edit -->
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BLE tracker help</title>
<link rel="stylesheet" href="style.css">
</head>
<body class="help">
<nav>
<p><a href="./">&larr; Live table</a></p>
<ul>
{contents}
</ul>
</nav>
{body}
</body>
</html>
"""


if __name__ == "__main__":
    OUT.write_text(page())
    print(f"wrote {OUT}")
