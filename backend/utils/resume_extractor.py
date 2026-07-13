# Resume text extraction utility
# Adapted from:
# - resume_text_extractor.py (Skills-Gap-Analysis, github.com/AnushaUKumar)
# - analyzer.py (SKANA, github.com/heyysiri/SKANA)
# Key changes: removed Flask dependency, added Streamlit file object support,
# integrated with GPT-4o-mini instead of LLaMA/Groq

import os
import tempfile
import PyPDF2
import docx

def extract_text_from_pdf(file_path: str) -> str:
    try:
        import fitz
        text = ""
        with fitz.open(file_path) as doc:
            for page in doc:
                text += page.get_text("text")
        return text
    except ImportError:
        with open(file_path, "rb") as f:
            reader = PyPDF2.PdfReader(f)
            return "".join(
                page.extract_text() or "" for page in reader.pages
            )


def extract_text_from_docx(file_path: str) -> str:
    try:
        import docx2txt
        return docx2txt.process(file_path)
    except ImportError:
        doc = docx.Document(file_path)
        return "\n".join(p.text for p in doc.paragraphs)


def extract_text_from_uploaded_file(uploaded_file) -> str:
    suffix = ".pdf" if uploaded_file.name.endswith(".pdf") else ".docx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(uploaded_file.read())
        tmp_path = tmp.name

    try:
        if suffix == ".pdf":
            return extract_text_from_pdf(tmp_path)
        else:
            return extract_text_from_docx(tmp_path)
    finally:
        os.remove(tmp_path)


def extract_text_from_plain(text: str) -> str:
    return text.strip()