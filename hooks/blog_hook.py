"""MkDocs hook: add a timestamp and a permalink under the title of every blog post.

Set the time in a post's front matter, e.g. ``date: 2026-03-28 14:30:00+01:00``
(the UTC offset is optional).
A plain date (``date: 2026-03-28``) shows the date only.
"""

import re
from datetime import date, datetime
from html import escape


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


def on_page_content(html, page, config, files):
    if not page.file.src_uri.startswith("blog/"):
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
