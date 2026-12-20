# arXiv LaTeX Source Package

This directory contains an arXiv-ready LaTeX manuscript (`main.tex`, `arxiv.sty`, `references.bib`, and `figures/`).

## Files
- `main.tex`: Full paper formatted in standard arXiv preprint layout (`pdflatex` compatible, using `\usepackage[T5,T1]{fontenc}` and `\vn{...}` so Vietnamese names and quotes render cleanly on TeX Live / Overleaf / arXiv AutoTeX).
- `arxiv.sty`: Preprint style sheet.
- `references.bib`: BibTeX references (`unsrtnat`).
- `figures/`: PNG figures referenced in `main.tex`.
- `../overleaf_arxiv.zip`: Ready-to-upload `.zip` project for **Overleaf** (`New Project -> Upload Project`).
- `../arxiv_submission.tar.gz`: Ready-to-upload source tarball for `https://arxiv.org/submit`.

## Before Uploading to Overleaf / arXiv
1. **Upload to Overleaf:** Go to Overleaf -> `New Project` -> `Upload Project` and select `report/overleaf_arxiv.zip` (default compiler **pdfLaTeX** works out of the box; XeLaTeX/LuaLaTeX is also supported).
2. **Update Author Information:** Edit the `\author{...}` block in `main.tex` to replace `Author One / Two / Three` and `author*@example.edu.vn` with your actual team names, affiliation, and emails, and remove the placeholder `\thanks{...}` note.
3. **Download / Submit to arXiv (`https://arxiv.org/submit`):**
   - Sign in with your arXiv account (obtain category endorsement for `cs.SI` or `cs.CL` if submitting for the first time).
   - Upload `arxiv_submission.tar.gz` (or the `.zip` archive).
   - Select primary category (e.g., `cs.SI` — Social and Information Networks) and optional cross-list (`cs.CL` — Computation and Language), license (e.g., `arXiv.org perpetual, non-exclusive license` or `CC BY 4.0`), and verify the generated PDF preview before final submission.
