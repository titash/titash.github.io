# titash.github.io

Personal blog and resume built with [MkDocs Simple Blog](https://github.com/FernandoCelmer/mkdocs-simple-blog).

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (Python package manager)

## Quick Start

```bash
# Install dependencies
uv sync

# Start local dev server (http://localhost:8000), auto-killing any previous server
bash scripts/serve.sh

# (Alternative explicit command)
# pkill -f "mkdocs serve" 2>/dev/null && uv run mkdocs serve
```

## Adding a New Blog Post

1. Create a markdown file in `docs/blog/`:

   ```
   docs/blog/my-new-post.md
   ```

2. Write your content with front matter and a title. Each post shows its
   timestamp and a permalink under the title (set a time with
   `date: 2026-03-28 14:30:00+01:00`, or just a date):

   ```markdown
   ---
   date: 2026-03-28 14:30:00+01:00
   title: My New Post
   ---

   # My New Post

   Your content here...
   ```

3. The blog page (`/blog/`) and the archive (`/archive/`) list every post in `docs/blog/` automatically, newest first. Also add it to the nav in `mkdocs.yml`:

   ```yaml
   nav:
     - Home: index.md
     - Resume: resume.md
     - Blog:
       - blog/my-new-post.md
       - blog/hello-world.md
   ```

## Updating the Resume

1. Edit `resume.json` with your updated information.
2. Regenerate the markdown and PDF:

   ```bash
   uv run python scripts/generate_resume.py
   ```

   This produces both `docs/resume.md` and `docs/pdf/resume.pdf` in one step. The PDF uses Noto Sans (`sudo apt-get install fonts-noto-core`), the same font as the website.

3. Preview locally with `bash scripts/serve.sh`.

## Deploying to GitHub Pages

Every push to `main` runs `.github/workflows/deploy.yml`. It builds the site, including the resume PDF printed from the `/resume/` page, and deploys it with `actions/upload-pages-artifact` and `actions/deploy-pages`. Settings → Pages → Source must be set to **GitHub Actions**.

## Project Structure

```
├── docs/                    # Source content
│   ├── index.md             # Home page
│   ├── resume.md            # Generated from resume.json
│   ├── blog/
│   │   └── hello-world.md    # Blog posts go here
│   └── stylesheets/
│       └── resume.css       # Resume & print styles
├── scripts/
│   └── generate_resume.py   # Converts resume.json → resume.md
├── resume.json              # Resume data (single source of truth)
└── mkdocs.yml               # Site configuration
```
