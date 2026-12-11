"""MkDocs hook: regenerate resume.md and resume.pdf from resume.json on every build."""

import importlib.util
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESUME_JSON = ROOT / "resume.json"
DOCS_PDF = ROOT / "docs" / "pdf" / "resume.pdf"

# Import generate() from scripts/generate_resume.py
_spec = importlib.util.spec_from_file_location(
    "generate_resume", ROOT / "scripts" / "generate_resume.py"
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
_generate = _mod.generate


def on_config(config, **kwargs):
    """Expose contact details from resume.json to the theme's left column."""
    if not RESUME_JSON.exists():
        return config
    import json
    p = json.loads(RESUME_JSON.read_text())["personal"]
    short = lambda url: url.split("//")[-1].rstrip("/")
    contact = [{"text": p["email"], "url": f"mailto:{p['email']}"}]
    if p.get("phone"):
        tel = p["phone"].replace(" ", "").replace("-", "")
        contact.append({"text": p["phone"], "url": f"tel:{tel}"})
    contact.append({"text": p["location"], "url": None})
    if p.get("github"):
        contact.append({"text": short(p["github"]), "url": p["github"]})
    if p.get("website"):
        contact.append({"text": short(p["website"]), "url": p["website"]})
    config.extra["contact"] = contact
    return config


def on_pre_build(config, **kwargs):
    """Regenerate resume.md and docs/pdf/resume.pdf from resume.json before each build."""
    if not RESUME_JSON.exists():
        return
    _generate()
    print("[resume_hook] Regenerated resume.md and resume.pdf from resume.json")


def on_serve(server, config, builder, **kwargs):
    """Watch resume.json so mkdocs serve rebuilds when it changes."""
    server.watch(str(RESUME_JSON), builder)


def _print_resume_page(site_dir, dest):
    """Print the built /resume/ page to PDF with headless Chromium.

    Returns True on success. The page's print stylesheet turns the two-column
    layout into a single ATS-friendly column, so the PDF matches the web page.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    page_path = Path(site_dir) / "resume" / "index.html"
    if not page_path.exists():
        return False
    exe = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE") or None
    data = json.loads(RESUME_JSON.read_text())["personal"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=exe)
        page = browser.new_page()
        page.goto(page_path.as_uri(), wait_until="networkidle")
        page.emulate_media(media="print")
        page.evaluate(
            "t => { document.title = t; }", f"{data['name']} – Resume"
        )
        page.pdf(
            path=str(dest), format="A4", print_background=True,
            margin={"top": "12mm", "bottom": "12mm", "left": "14mm", "right": "14mm"},
            outline=True, tagged=True,
        )
        browser.close()
    return True


def on_post_build(config, **kwargs):
    """Put the resume PDF into the built site.

    Prefer printing the rendered /resume/ page (identical look to the website);
    fall back to the ReportLab PDF when Playwright/Chromium is not available.
    """
    site_dir = config.get("site_dir", str(ROOT / "site"))
    dest = os.path.join(site_dir, "pdf", "resume.pdf")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        if _print_resume_page(site_dir, dest):
            print("[resume_hook] Printed resume.pdf from the /resume/ page")
            return
    except Exception as exc:  # keep the build working without a browser
        print(f"[resume_hook] Could not print the resume page ({exc}); using the ReportLab PDF")
    if DOCS_PDF.exists():
        shutil.copy2(str(DOCS_PDF), dest)
