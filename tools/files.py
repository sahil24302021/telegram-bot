"""
JARVIS 2.0 — File Creation Tools
Create .txt, .py, .html, .css, .docx, .pdf files anywhere on the system.
"""

import datetime
from pathlib import Path

from docx import Document
from fpdf import FPDF


DESKTOP = Path.home() / "Desktop"
DOCUMENTS = Path.home() / "Documents"


def _ensure_dir(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)


def create_text_file(path: Path, content: str) -> bool:
    try:
        _ensure_dir(path)
        path.write_text(content, encoding="utf-8")
        return path.is_file()
    except Exception:
        return False


def _inline_md(paragraph, text: str):
    """Apply **bold** and *italic* markdown inline to a docx paragraph."""
    import re
    pattern = re.compile(r'\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`|([^*`]+)', re.DOTALL)
    for m in pattern.finditer(text):
        bold, italic, code, plain = m.group(1), m.group(2), m.group(3), m.group(4)
        if bold:
            run = paragraph.add_run(bold)
            run.bold = True
        elif italic:
            run = paragraph.add_run(italic)
            run.italic = True
        elif code:
            run = paragraph.add_run(code)
            run.font.name = "Courier New"
        elif plain:
            paragraph.add_run(plain)


def create_docx(path: Path, content: str, title: str = "") -> bool:
    """Create a professionally formatted .docx file from Markdown content."""
    import re
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    try:
        _ensure_dir(path)
        doc = Document()

        # ── Set professional default style ──
        style = doc.styles["Normal"]
        style.font.name = "Calibri"
        style.font.size = Pt(11)
        style.paragraph_format.space_after = Pt(6)

        # ── Title ──
        if title:
            t = doc.add_heading(title, level=0)
            t.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in t.runs:
                run.font.color.rgb = RGBColor(0x1F, 0x49, 0x7D)

        for raw_line in content.splitlines():
            line = raw_line.rstrip()
            stripped = line.strip()

            # Skip raw markdown "title" if it duplicates the title param
            if title and stripped.lower().replace("# ", "").strip() == title.lower():
                continue

            # ── Horizontal rule ──
            if stripped in ("---", "***", "___"):
                p = doc.add_paragraph()
                pPr = p._p.get_or_add_pPr()
                pBdr = OxmlElement("w:pBdr")
                bottom = OxmlElement("w:bottom")
                bottom.set(qn("w:val"), "single")
                bottom.set(qn("w:sz"), "6")
                bottom.set(qn("w:space"), "1")
                bottom.set(qn("w:color"), "AAAAAA")
                pBdr.append(bottom)
                pPr.append(pBdr)
                continue

            # ── Headings: #, ##, ### ──
            m = re.match(r'^(#{1,4})\s+(.+)', stripped)
            if m:
                level = min(len(m.group(1)), 3)
                text = m.group(2).strip("#").strip()
                h = doc.add_heading(text, level=level)
                for run in h.runs:
                    run.font.color.rgb = RGBColor(0x1F, 0x49, 0x7D)
                continue

            # ── Bullet points: * item or - item ──
            m = re.match(r'^[*\-]\s+(.+)', stripped)
            if m:
                text = m.group(1)
                p = doc.add_paragraph(style="List Bullet")
                _inline_md(p, text)
                p.paragraph_format.space_after = Pt(3)
                continue

            # ── Numbered list: 1. item ──
            m = re.match(r'^\d+\.\s+(.+)', stripped)
            if m:
                text = m.group(1)
                p = doc.add_paragraph(style="List Number")
                _inline_md(p, text)
                p.paragraph_format.space_after = Pt(3)
                continue

            # ── Standalone bold line (whole line is **text**) ──
            m = re.match(r'^\*\*(.+?)\*\*\s*:?\s*$', stripped)
            if m:
                p = doc.add_paragraph()
                run = p.add_run(m.group(1))
                run.bold = True
                run.font.size = Pt(12)
                p.paragraph_format.space_before = Pt(8)
                continue

            # ── Empty line ──
            if not stripped:
                doc.add_paragraph("")
                continue

            # ── Regular paragraph with inline markdown ──
            p = doc.add_paragraph()
            _inline_md(p, stripped)

        doc.save(str(path))
        return path.is_file()

    except Exception as e:
        print(f"DOCX error: {e}")
        import traceback; traceback.print_exc()
        return False


def create_pdf(path: Path, content: str, title: str = "") -> bool:
    """Create a PDF from Markdown content with basic formatting."""
    import re
    try:
        _ensure_dir(path)
        pdf = FPDF()
        pdf.add_page()
        pdf.set_margins(20, 20, 20)

        if title:
            pdf.set_font("Arial", "B", 18)
            pdf.cell(0, 12, title, ln=1, align="C")
            pdf.ln(6)

        for raw_line in content.splitlines():
            stripped = raw_line.strip()

            if not stripped:
                pdf.ln(4)
                continue

            # Headings
            m = re.match(r'^(#{1,4})\s+(.+)', stripped)
            if m:
                level = len(m.group(1))
                sizes = {1: 16, 2: 14, 3: 12, 4: 11}
                pdf.set_font("Arial", "B", sizes.get(level, 12))
                text = re.sub(r'\*\*(.+?)\*\*', r'\1', m.group(2))
                safe = text.encode("latin-1", errors="replace").decode("latin-1")
                pdf.ln(4)
                pdf.cell(0, 8, safe, ln=1)
                pdf.set_font("Arial", size=11)
                continue

            # Strip inline markdown for PDF
            clean = re.sub(r'\*\*(.+?)\*\*', r'\1', stripped)
            clean = re.sub(r'\*(.+?)\*', r'\1', clean)
            clean = re.sub(r'`(.+?)`', r'\1', clean)
            clean = re.sub(r'^[*\-]\s+', '• ', clean)
            clean = re.sub(r'^\d+\.\s+', '', clean)
            safe = clean.encode("latin-1", errors="replace").decode("latin-1")

            pdf.set_font("Arial", size=11)
            pdf.multi_cell(0, 7, safe)

        pdf.output(str(path))
        return path.is_file()
    except Exception as e:
        print(f"PDF error: {e}")
        return False



def create_file(filepath: str, content: str, title: str = "") -> tuple[bool, str]:
    """
    Create a file at the given path with the given content.
    Supports: .txt, .py, .html, .css, .js, .md, .docx, .pdf
    Returns (success, absolute_path_string)
    """
    path = Path(filepath).expanduser()
    ext = path.suffix.lower()

    if ext == ".docx":
        ok = create_docx(path, content, title)
    elif ext == ".pdf":
        ok = create_pdf(path, content, title)
    else:
        ok = create_text_file(path, content)

    return ok, str(path)


def save_to_desktop(filename: str, content: str, title: str = "") -> tuple[bool, str]:
    """Save a file directly to the Desktop."""
    path = DESKTOP / filename
    return create_file(str(path), content, title)


def save_to_documents(filename: str, content: str, title: str = "") -> tuple[bool, str]:
    """Save a file to the Documents folder."""
    path = DOCUMENTS / filename
    return create_file(str(path), content, title)


def create_project_folder(name: str, base: Path = DESKTOP) -> tuple[bool, str]:
    """Create a project folder with basic structure."""
    try:
        folder = base / name
        folder.mkdir(parents=True, exist_ok=True)
        return True, str(folder)
    except Exception:
        return False, ""


def find_file(name_part: str, search_root: Path = DOCUMENTS, max_results: int = 5) -> list[Path]:
    """Find files by partial name match."""
    results = []
    name_part = name_part.lower()
    for f in search_root.rglob("*.*"):
        if name_part in f.name.lower() and f.is_file():
            results.append(f)
            if len(results) >= max_results:
                break
    # Also search Desktop
    for f in DESKTOP.rglob("*.*"):
        if name_part in f.name.lower() and f.is_file():
            if f not in results:
                results.append(f)
            if len(results) >= max_results:
                break
    return results


def delete_file(path: Path) -> bool:
    try:
        path.unlink()
        return True
    except Exception:
        return False
