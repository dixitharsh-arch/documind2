import csv
from pathlib import Path

import pdfplumber
from docx import Document

from app.ingestion.cleaner import clean_text


def make_unit(text, path, page=None):
    """Every loader returns this same shape."""
    return {"text": clean_text(text), "source": Path(path).name, "page": page}


def format_table(rows):
    """Write each row with its column names, so columns never mix."""
    rows = [[" ".join((cell or "").split()) for cell in row] for row in rows]
    if len(rows) < 2:
        return " | ".join(rows[0]) if rows else ""
    header, body = rows[0], rows[1:]
    return "\n".join(
        "; ".join(f"{name}: {value}" for name, value in zip(header, row) if value)
        for row in body
    )


def page_text(page):
    """Read a page top to bottom, handling tables separately."""
    parts, top = [], 0
    for table in sorted(page.find_tables(), key=lambda t: t.bbox[1]):
        rows = table.extract()
        if len(rows[0]) < 2:  # a one-column "table" is usually just a border box
            continue
        table_top, table_bottom = table.bbox[1], table.bbox[3]
        if table_top > top:
            above = page.crop((0, top, page.width, table_top))
            parts.append(above.extract_text() or "")
        parts.append(format_table(rows))
        top = max(top, table_bottom)

    if top < page.height:
        parts.append(page.crop((0, top, page.width, page.height)).extract_text() or "")
    return "\n".join(parts)


def load_pdf(path):
    with pdfplumber.open(path) as pdf:
        return [
            make_unit(page_text(page), path, number)
            for number, page in enumerate(pdf.pages, start=1)
        ]


def load_docx(path):
    text = "\n".join(p.text for p in Document(path).paragraphs)
    return [make_unit(text, path)]


def load_txt(path):
    return [make_unit(Path(path).read_text(encoding="utf-8"), path)]


def load_csv(path):
    with open(path, newline="", encoding="utf-8") as file:
        rows = csv.DictReader(file)
        return [
            make_unit(", ".join(f"{k}: {v}" for k, v in row.items()), path)
            for row in rows
        ]


LOADERS = {".pdf": load_pdf, ".docx": load_docx, ".txt": load_txt, ".csv": load_csv}


def load_document(path):
    """Pick the right loader from the file extension."""
    extension = Path(path).suffix.lower()
    if extension not in LOADERS:
        raise ValueError(f"Unsupported file type: {extension}")
    return LOADERS[extension](path)