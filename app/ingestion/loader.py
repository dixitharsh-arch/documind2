import csv
import sys
from pathlib import Path
import sys
from pathlib import Path

from docx import Document
from pypdf import PdfReader
from cleaner import clean_text



def make_unit(text, path, page=None):
    """Every loader returns this same shape."""
    return {"text": clean_text(text), "source": Path(path).name, "page": page}


def load_pdf(path):
    reader = PdfReader(path)
    return [
        make_unit(page.extract_text() or "", path, number)
        for number, page in enumerate(reader.pages, start=1)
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


if __name__ == "__main__":
    units = load_document(sys.argv[1])
    print("Units:", len(units))
    print("Empty units:", sum(1 for u in units if not u["text"]))
    print("Preview:")
    print(units[0]["text"][:300])