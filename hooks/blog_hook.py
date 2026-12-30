"""MkDocs hook for the blog.

- Adds a timestamp and a permalink under the title of every blog post.
- Fills docs/blog/index.md and docs/archive.md with a list of all posts,
  newest first.

Set the time in a post's front matter, e.g. ``date: 2026-03-28 14:30:00+01:00``
(the UTC offset is optional).
A plain date (``date: 2026-03-28``) shows the date only.
"""

import re
from datetime import date, datetime, timezone
from html import escape

import yaml

INDEX = "blog/index.md"
ARCHIVE = "archive.md"


def _when(value):
    """Return (iso, label) for a front-matter date or datetime."""
    if isinstance(value, datetime):
        label = f"{value.day} {value:%B %Y}, {value:%H:%M}"
        if value.utcoffset() is not None:
            hours = value.utcoffset().total_seconds() / 3600
            label += " UTC" if hours == 0 else f" UTC{hours:+g}"
        return value.isoformat(), label
    if isinstance(value, date):
        return value.isoformat(), f"{value.day} {value:%B %Y}"
    text = str(value)
    return text, text


def _sort_key(value):
    """Comparable UTC datetime for a front-matter date."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    return datetime.min.replace(tzinfo=timezone.utc)


def _front_matter(path):
    text = open(path, encoding="utf-8").read()
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    return (yaml.safe_load(m.group(1)) or {}) if m else {}


def _posts(files):
    """Return (date, title, file) for every blog post, newest first."""
    posts = []
    for f in files.documentation_pages():
        if f.src_uri.startswith("blog/") and f.src_uri != INDEX:
            meta = _front_matter(f.abs_src_path)
            title = meta.get("title") or f.name.replace("-", " ").title()
            posts.append((meta.get("date"), str(title), f))
    posts.sort(key=lambda p: _sort_key(p[0]), reverse=True)
    return posts


def _blog_list(posts):
    """Blog index: title on the left, date and time on the right."""
    items = []
    for when, title, f in posts:
        href = f.url[len("blog/"):]  # relative to /blog/
        date_html = ""
        if when:
            iso, label = _when(when)
            date_html = f'<time datetime="{escape(iso)}">{escape(label)}</time>'
        items.append(
            f'<li><a href="{escape(href)}">{escape(title)}</a>'
            f' <span class="post-date">{date_html}</span></li>'
        )
    return '<ul class="post-list">\n' + "\n".join(items) + "\n</ul>"


def _archive_list(posts):
    """Archive: one flat list, the date on its own line above each title."""
    items = []
    for when, title, f in posts:
        date_html = ""
        if when:
            iso, label = _when(when)
            if isinstance(when, datetime):
                label = _when(when.date())[1]  # the day is enough here
            date_html = f'<time datetime="{escape(iso)}">{escape(label)}</time>'
        # f.url is relative to the site root; the archive is one level down.
        items.append(f'<li>{date_html}<a href="../{escape(f.url)}">{escape(title)}</a></li>')
    return '<ul class="archive-list">\n' + "\n".join(items) + "\n</ul>"


def on_page_markdown(markdown, page, config, files):
    """Replace the {{ posts }} marker in the blog index and the archive."""
    render = {INDEX: _blog_list, ARCHIVE: _archive_list}.get(page.file.src_uri)
    if render is None:
        return markdown
    posts = _posts(files)
    return markdown.replace("{{ posts }}", render(posts) if posts else "No posts yet.")


def on_page_content(html, page, config, files):
    if not page.file.src_uri.startswith("blog/") or page.file.src_uri == INDEX:
        return html
    parts = []
    if page.meta.get("date"):
        iso, label = _when(page.meta["date"])
        parts.append(f'<time datetime="{escape(iso)}">{escape(label)}</time>')
    url = page.canonical_url or page.abs_url
    parts.append(f'<a class="permalink" href="{escape(url)}" rel="bookmark">Permalink</a>')
    meta = f'<p class="post-meta">{" · ".join(parts)}</p>'
    # Place it right under the post title, or at the top if there is none.
    html, n = re.subn(r"(</h1>)", r"\1" + meta.replace("\\", "\\\\"), html, count=1)
    return html if n else meta + html
