from io import BytesIO
from pypdf import PdfReader

def extract_resume_text(filename, file_bytes):
    if filename.lower().endswith(".txt"):
        return file_bytes.decode("utf-8", errors="ignore").strip()
    reader = PdfReader(BytesIO(file_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n".join(pages).strip()
    if not text:
        raise ValueError("No selectable text was found in this PDF. Try a text-based PDF or TXT file.")
    return text
