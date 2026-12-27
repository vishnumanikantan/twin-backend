from pathlib import Path
from pypdf import PdfReader

SRC = Path("app/docs")            # put linkedin.pdf, resume.pdf, capabilities.pdf here
OUT = Path("app/prompts")

def pdf_to_text(path: Path) -> str:
    reader = PdfReader(path)
    pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n\n".join(pages)
    # tidy up: drop empty lines and stray spaces
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for pdf in SRC.glob("*.pdf"):
        text = pdf_to_text(pdf)
        out_file = OUT / f"{pdf.stem}.md"
        out_file.write_text(text, encoding="utf-8")
        print(f"{pdf.name}: {len(reader_pages := text.splitlines())} lines -> {out_file}")