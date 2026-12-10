"""Generate docs/resume.md and docs/pdf/resume.pdf from resume.json.

The PDF is built to be ATS-friendly: a single column of real, selectable text
in one font family (Noto Sans, the same font as the website), standard section
headings, plain bullets, consistent "Mon YYYY" dates and document metadata.
"""

import json
from datetime import date
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
RESUME_JSON = ROOT / "resume.json"
RESUME_MD = ROOT / "docs" / "resume.md"
PDF_PATH = ROOT / "docs" / "pdf" / "resume.pdf"

# Colors shared with docs/stylesheets/resume.css
COLOR_TEXT = HexColor("#333333")
COLOR_HEADING = HexColor("#222222")
COLOR_MUTED = HexColor("#727272")
COLOR_LINK = HexColor("#3399cc")
COLOR_RULE = HexColor("#e5e5e5")

# One font family everywhere (matches the website's "Noto Sans").
FONT_DIRS = [
    ROOT / "fonts",
    Path("/usr/share/fonts/truetype/noto"),
]
FONT_FILES = {
    "Body": "NotoSans-Regular.ttf",
    "Body-Bold": "NotoSans-Bold.ttf",
    "Body-Italic": "NotoSans-Italic.ttf",
    "Body-BoldItalic": "NotoSans-BoldItalic.ttf",
}

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _register_fonts():
    for name, filename in FONT_FILES.items():
        for d in FONT_DIRS:
            path = d / filename
            if path.exists():
                pdfmetrics.registerFont(TTFont(name, str(path)))
                break
        else:
            raise FileNotFoundError(
                f"{filename} not found in {', '.join(map(str, FONT_DIRS))}. "
                "Install it with: sudo apt-get install fonts-noto-core"
            )
    pdfmetrics.registerFontFamily(
        "Body", normal="Body", bold="Body-Bold",
        italic="Body-Italic", boldItalic="Body-BoldItalic",
    )


# ---------- shared helpers ----------

def fmt_date(value):
    """'2022-07' -> 'Jul 2022'; 'present' -> 'Present'."""
    if not value or value.lower() == "present":
        return "Present"
    year, _, month = value.partition("-")
    return f"{MONTHS[int(month) - 1]} {year}" if month else year


def date_range(item):
    return f"{fmt_date(item['startDate'])} – {fmt_date(item['endDate'])}"


def skill_label(key):
    """'infrastructureAndDevOps' -> 'Infrastructure & DevOps'."""
    words = "".join(f" {c}" if c.isupper() else c for c in key).split()
    label = " ".join(w[0].upper() + w[1:] for w in words)
    return label.replace(" And ", " & ").replace("Dev Ops", "DevOps")


def contact_items(p):
    """Return (text, href) pairs for the contact line."""
    items = [(p["email"], f"mailto:{p['email']}")]
    if p.get("phone"):
        items.append((p["phone"], f"tel:{p['phone'].replace(' ', '').replace('-', '')}"))
    if p.get("website"):
        items.append((p["website"].split("//")[-1].rstrip("/"), p["website"]))
    if p.get("github"):
        items.append((p["github"].split("//")[-1].rstrip("/"), p["github"]))
    if p.get("linkedin"):
        items.append((p["linkedin"].split("//")[-1].rstrip("/"), p["linkedin"]))
    items.append((p["location"], None))
    return items


# ---------- PDF ----------

def generate_pdf(data):
    _register_fonts()
    PDF_PATH.parent.mkdir(parents=True, exist_ok=True)
    p = data["personal"]

    def style(name, **kw):
        base = dict(fontName="Body", fontSize=9.5, leading=13.5, textColor=COLOR_TEXT)
        base.update(kw)
        return ParagraphStyle(name, **base)

    s_name = style("name", fontName="Body-Bold", fontSize=22, leading=26, textColor=COLOR_HEADING)
    s_title = style("title", fontSize=11.5, leading=15, textColor=COLOR_MUTED)
    s_contact = style("contact", fontSize=9, leading=12.5, textColor=COLOR_TEXT)
    s_updated = style("updated", fontSize=8, leading=11, textColor=COLOR_MUTED)
    s_h2 = style("h2", fontName="Body-Bold", fontSize=12, leading=15, textColor=COLOR_HEADING,
                 spaceBefore=9, spaceAfter=2)
    s_body = style("body")
    s_role = style("role", fontName="Body-Bold", fontSize=10, leading=13.5, textColor=COLOR_HEADING)
    s_dates = style("dates", fontSize=9, leading=13.5, textColor=COLOR_MUTED, alignment=TA_RIGHT)
    s_meta = style("meta", fontName="Body-Italic", fontSize=9, leading=12.5, textColor=COLOR_MUTED)
    s_bullet = style("bullet", fontSize=9.5, leading=13)
    s_skill = style("skill", fontSize=9.5, leading=13.5, leftIndent=0)

    doc = SimpleDocTemplate(
        str(PDF_PATH), pagesize=A4,
        leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
        title=f"{p['name']} – Resume", author=p["name"], subject=p["title"],
        keywords=", ".join(s for group in data["skills"].values() for s in group),
        creator="titash.github.io resume generator",
    )
    width = doc.width - 12  # the frame keeps 6pt padding on each side

    def link(text, href):
        t = escape(text)
        return f'<a href="{escape(href)}" color="#3399cc">{t}</a>' if href else t

    def section(title):
        return [
            Paragraph(escape(title), s_h2),
            HRFlowable(width="100%", thickness=0.6, color=COLOR_RULE, spaceBefore=0, spaceAfter=4),
        ]

    def bullets(items):
        return ListFlowable(
            [ListItem(Paragraph(escape(h), s_bullet), leftIndent=11, value="•", bulletFontName="Body") for h in items],
            bulletType="bullet", start="•", bulletFontName="Body", bulletFontSize=9,
            leftIndent=11, bulletOffsetY=0, spaceBefore=1,
        )

    def heading_row(left_html, right_text):
        t = Table(
            [[Paragraph(left_html, s_role), Paragraph(escape(right_text), s_dates)]],
            colWidths=[width * 0.74, width * 0.26], hAlign="LEFT",
        )
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        return t

    story = [
        Paragraph(escape(p["name"]), s_name),
        Paragraph(escape(p["title"]), s_title),
        Spacer(1, 2),
        Paragraph("  ·  ".join(link(t, h) for t, h in contact_items(p)), s_contact),
        Paragraph(f"Updated on {date.today():%B} {date.today().day}, {date.today().year}", s_updated),
    ]

    story += section("Summary")
    story.append(Paragraph(escape(data["summary"]), s_body))

    story += section("Skills")
    for key, items in data["skills"].items():
        story.append(Paragraph(f"<b>{escape(skill_label(key))}:</b> {escape(', '.join(items))}", s_skill))

    story += section("Work Experience")
    for i, job in enumerate(data["experience"]):
        block = [
            heading_row(
                f"{escape(job['role'])}, <font name='Body'>{escape(job['company'])}</font>",
                date_range(job),
            ),
            Paragraph(f"{escape(job['location'])}  ·  {escape(job['description'])}", s_meta),
            bullets(job["highlights"][:2]),
        ]
        story.append(KeepTogether(block))
        if len(job["highlights"]) > 2:
            story.append(bullets(job["highlights"][2:]))
        story.append(Spacer(1, 6 if i < len(data["experience"]) - 1 else 0))

    if data.get("projects"):
        story += section("Projects")
        for proj in data["projects"]:
            name = escape(proj["name"])
            if proj.get("url"):
                url = escape(proj["url"])
                name += f'  <font name="Body" size="9"><a href="{url}" color="#3399cc">{url.split("//")[-1]}</a></font>'
            story.append(KeepTogether([
                Paragraph(name, s_role),
                Paragraph(f"{escape(proj['description'])}  ·  {escape(', '.join(proj['technologies']))}", s_meta),
                bullets(proj["highlights"]),
                Spacer(1, 4),
            ]))

    story += section("Education")
    for edu in data["education"]:
        story.append(heading_row(
            f"{escape(edu['degree'])} in {escape(edu['field'])}",
            edu["year"].replace("-", " – "),
        ))
        story.append(Paragraph(f"{escape(edu['institution'])}, {escape(edu['location'])}", s_meta))

    if data.get("certifications"):
        story += section("Certifications")
        for cert in data["certifications"]:
            story.append(Paragraph(f"<b>{escape(cert['name'])}</b>, {escape(cert['issuer'])}", s_body))

    if data.get("languages"):
        story += section("Languages")
        story.append(Paragraph(
            "  ·  ".join(f"<b>{escape(l['name'])}</b> ({escape(l['level'])})" for l in data["languages"]),
            s_body,
        ))

    doc.build(story)
    print(f"Generated {PDF_PATH}")


# ---------- Markdown (website) ----------

def generate_markdown(data):
    p = data["personal"]
    # One contact detail per line: email, phone, address, GitHub, site.
    items = dict(zip(["email", "phone"], contact_items(p)[:2]))
    lines = [
        f"[{p['email']}](mailto:{p['email']})",
        items.get("phone") and f"[{items['phone'][0]}]({items['phone'][1]})",
        p["location"],
        p.get("github") and f"[{p['github'].split('//')[-1].rstrip('/')}]({p['github']})",
        p.get("website") and f"[{p['website'].split('//')[-1].rstrip('/')}]({p['website']})",
    ]
    contact = "  \n".join(line for line in lines if line)
    L = [
        f"# {p['name']}",
        "",
        f"**{p['title']}**",
        "{: .resume-title }",
        "",
        contact,
        "{: .resume-contact }",
        "",
        '<a class="pdf-download-btn" href="../pdf/resume.pdf" download title="Download resume as PDF" aria-label="Download resume as PDF"><img src="../images/pdf-icon.svg" alt=""></a>',
        "",
        "## Summary",
        "",
        data["summary"],
        "",
        "## Skills",
        "",
    ]
    for key, items in data["skills"].items():
        L.append(f"- **{skill_label(key)}:** {', '.join(items)}")
    L += ["", "## Work Experience", ""]
    for job in data["experience"]:
        L += [
            f"### {job['role']}, {job['company']} <span class=\"resume-dates\">{date_range(job)}</span>",
            "",
            f"*{job['location']} · {job['description']}*",
            "",
        ]
        L += [f"- {h}" for h in job["highlights"]]
        L.append("")
    if data.get("projects"):
        L += ["## Projects", ""]
        for proj in data["projects"]:
            title = f"[{proj['name']}]({proj['url']})" if proj.get("url") else proj["name"]
            L += [f"### {title}", "", f"*{proj['description']} · {', '.join(proj['technologies'])}*", ""]
            L += [f"- {h}" for h in proj["highlights"]]
            L.append("")
    L += ["## Education", ""]
    for edu in data["education"]:
        L += [
            f"### {edu['degree']} in {edu['field']} <span class=\"resume-dates\">{edu['year'].replace('-', ' – ')}</span>",
            "",
            f"*{edu['institution']}, {edu['location']}*",
            "",
        ]
    if data.get("certifications"):
        L += ["## Certifications", ""]
        L += [f"- **{c['name']}**, {c['issuer']}" for c in data["certifications"]]
        L.append("")
    if data.get("languages"):
        L += ["## Languages", ""]
        L.append(" · ".join(f"**{l['name']}** ({l['level']})" for l in data["languages"]))
        L.append("")
    RESUME_MD.write_text("\n".join(L) + "\n")
    print(f"Generated {RESUME_MD}")


def generate():
    data = json.loads(RESUME_JSON.read_text())
    generate_markdown(data)
    generate_pdf(data)


if __name__ == "__main__":
    generate()
