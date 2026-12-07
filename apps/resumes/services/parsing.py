"""
Universal PDF and DOCX upload validation and text extraction.
Resilient multi-engine pipeline for both local and PaaS hosts (e.g., PythonAnywhere):
1) PyMuPDF (pymupdf / legacy fitz) native text & blocks
2) Pure-Python pypdf fallback (zero C++/libGL dependencies)
3) Optional offline RapidOCR (when PyMuPDF + RapidOCR native libs are available)
4) Optional Gemini Vision PDF extraction (when GEMINI_API_KEY is configured)
"""

import io
import logging
import re
from pathlib import Path
from django.conf import settings

from apps.ai_engine.catalog import get_default_model
from apps.resumes.services.schema import empty_resume_content, normalize_resume_content

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
DISALLOWED_CONTENT_TYPES = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "text/html",
    "application/x-msdownload",
    "application/x-executable",
}

_OCR_ENGINE = None


def _get_ocr_engine():
    """Lazy-load RapidOCR singleton so ONNX models initialize once."""
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


class ResumeParsingError(Exception):
    """Safe user-facing upload/parsing validation error."""


def extract_basic_structure(text: str) -> dict:
    """
    Build an initial normalized resume dict solely from extracted text.
    Only extracts obvious contact tokens and preserves full text for review.
    """
    content = empty_resume_content()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines:
        first_line = lines[0]
        if len(first_line) <= 70 and "@" not in first_line:
            content["basics"]["full_name"] = first_line

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    if email_match:
        content["basics"]["email"] = email_match.group(0)

    phone_match = re.search(r"(\+?\d[\d\s\-()]{7,18}\d)", text)
    if phone_match:
        content["basics"]["phone"] = phone_match.group(1).strip()

    github_match = re.search(r"https?://(?:www\.)?github\.com/[^\s,)>]+", text, re.IGNORECASE)
    if github_match:
        content["basics"]["github"] = github_match.group(0)

    linkedin_match = re.search(r"https?://(?:[\w]+\.)?linkedin\.com/in/[^\s,)>]+", text, re.IGNORECASE)
    if linkedin_match:
        content["basics"]["linkedin"] = linkedin_match.group(0)

    return normalize_resume_content(content)


def parse_uploaded_resume(uploaded_file) -> dict:
    """
    Validate extension, content type, size, and extract text (with OCR fallback for scanned PDFs).
    Returns {"ext", "source_type", "text", "extraction_method", "is_scanned", "structured_content"}.
    """
    if uploaded_file is None:
        raise ResumeParsingError("Please choose a PDF or DOCX file to upload.")

    original_name = getattr(uploaded_file, "name", "") or ""
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ResumeParsingError("Unsupported file type. Please upload a .pdf or .docx resume.")

    max_bytes = getattr(settings, "MAX_RESUME_UPLOAD_BYTES", 10 * 1024 * 1024)
    size = getattr(uploaded_file, "size", 0) or 0
    if size <= 0:
        raise ResumeParsingError("The uploaded file appears to be empty.")
    if size > max_bytes:
        max_mb = getattr(settings, "MAX_RESUME_UPLOAD_MB", 10)
        raise ResumeParsingError(f"File exceeds the maximum upload limit of {max_mb} MB.")

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower().split(";")[0].strip()
    if content_type in DISALLOWED_CONTENT_TYPES:
        raise ResumeParsingError(
            f"Unexpected file content type '{content_type}' for a {ext.upper()} upload."
        )

    uploaded_file.seek(0)
    raw_bytes = uploaded_file.read()
    uploaded_file.seek(0)

    if len(raw_bytes) > max_bytes:
        max_mb = getattr(settings, "MAX_RESUME_UPLOAD_MB", 10)
        raise ResumeParsingError(f"File exceeds the maximum upload limit of {max_mb} MB.")

    if ext == ".pdf":
        text, method = extract_pdf_text_universal(raw_bytes)
        source_type = "uploaded_pdf"
        is_scanned = method in ("ocr", "gemini_vision")
    else:
        text = _extract_docx_text(raw_bytes)
        method = "docx"
        source_type = "uploaded_docx"
        is_scanned = False

    return {
        "ext": ext,
        "source_type": source_type,
        "text": text,
        "extraction_method": method,
        "is_scanned": is_scanned,
        "structured_content": extract_basic_structure(text) if text else empty_resume_content(),
    }


def _import_pymupdf():
    try:
        import pymupdf

        return pymupdf
    except ImportError:
        import fitz

        return fitz


def _ocr_pdf_pages(doc, max_pages: int = 8) -> str:
    """Render PDF pages to images via PyMuPDF and extract text with local RapidOCR."""
    try:
        engine = _get_ocr_engine()
    except Exception:
        return ""

    extracted_lines: list[str] = []
    try:
        for idx in range(min(doc.page_count, max_pages)):
            page = doc[idx]
            pix = page.get_pixmap(dpi=200, alpha=False)
            img_bytes = pix.tobytes("png")
            result, _ = engine(img_bytes)
            if result:
                for item in result:
                    if len(item) >= 2 and str(item[1]).strip():
                        extracted_lines.append(str(item[1]).strip())
    except Exception:
        return ""
    return "\n".join(extracted_lines).strip()


def _extract_with_pypdf(raw_bytes: bytes) -> tuple[str, int]:
    """Pure-Python PDF extraction fallback using pypdf (works everywhere without C++ libs)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw_bytes), strict=False)
    if reader.is_encrypted:
        res = reader.decrypt("")
        if not res:
            raise ResumeParsingError(
                "This PDF requires a user password to open. Please unlock it before uploading."
            )
    page_count = len(reader.pages)
    if page_count == 0:
        raise ResumeParsingError("This PDF has no pages.")

    chunks: list[str] = []
    for page in reader.pages:
        try:
            txt = (page.extract_text() or "").strip()
            if txt:
                chunks.append(txt)
        except Exception:
            continue
    return "\n".join(chunks).strip(), page_count


def _gemini_vision_pdf_extract(raw_bytes: bytes) -> str:
    """Optional multimodal extraction when GEMINI_API_KEY is configured and local OCR yielded empty."""
    api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
    if not api_key:
        return ""
    try:
        from google import genai
        from google.genai import types

        model_id = get_default_model("gemini") or "gemini-3.5-flash"
        client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=30000))
        response = client.models.generate_content(
            model=model_id,
            contents=[
                types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"),
                "Transcribe all readable text from this resume PDF verbatim. Return plain text only without inventing anything.",
            ],
        )
        return (getattr(response, "text", "") or "").strip()
    except Exception:
        return ""


def extract_pdf_text_universal(raw_bytes: bytes) -> tuple[str, str]:
    """
    Extract text from any valid PDF using multiple resilient engines:
    1) PyMuPDF native text/blocks (including empty-password unlock)
    2) Pure-Python pypdf fallback (if PyMuPDF is unavailable or fails)
    3) Local RapidOCR on rendered pages for scanned/image PDFs
    4) Optional Gemini Vision fallback if configured
    Returns (extracted_text, method_used).
    """
    if b"%PDF" not in raw_bytes[:1024]:
        raise ResumeParsingError("The uploaded file is not a valid PDF document.")

    native_text = ""
    opened_by_any_reader = False
    pymupdf_doc = None

    # 1. Try PyMuPDF (pymupdf or legacy fitz)
    try:
        pymupdf_mod = _import_pymupdf()
        pymupdf_doc = pymupdf_mod.open(stream=raw_bytes, filetype="pdf")
        if pymupdf_doc.is_encrypted:
            if not pymupdf_doc.authenticate(""):
                pymupdf_doc.close()
                raise ResumeParsingError(
                    "This PDF requires a user password to open. Please unlock it before uploading."
                )
        if pymupdf_doc.page_count == 0:
            pymupdf_doc.close()
            raise ResumeParsingError("This PDF has no pages.")

        opened_by_any_reader = True
        pages_text: list[str] = []
        for page in pymupdf_doc:
            txt = (page.get_text("text") or "").strip()
            if len(re.sub(r"\s+", "", txt)) < 15:
                blocks = page.get_text("blocks") or []
                block_text = "\n".join(
                    str(b[4]).strip() for b in blocks if len(b) >= 5 and isinstance(b[4], str) and b[4].strip()
                )
                if len(block_text) > len(txt):
                    txt = block_text
            if txt:
                pages_text.append(txt)
        native_text = "\n".join(pages_text).strip()
    except ResumeParsingError:
        raise
    except Exception as exc:
        logger.warning("PyMuPDF extraction skipped (%s); trying pure-Python pypdf fallback.", type(exc).__name__)

    try:
        if len(re.sub(r"\s+", "", native_text)) >= 40:
            return native_text, "native"

        # 2. Pure-Python pypdf fallback (if PyMuPDF wasn't installed, errored, or returned little text)
        try:
            pypdf_text, _ = _extract_with_pypdf(raw_bytes)
            opened_by_any_reader = True
            if len(re.sub(r"\s+", "", pypdf_text)) > len(re.sub(r"\s+", "", native_text)):
                native_text = pypdf_text
            if len(re.sub(r"\s+", "", native_text)) >= 40:
                return native_text, "pypdf"
        except ResumeParsingError:
            raise
        except Exception as exc:
            logger.warning("pypdf extraction failed (%s).", type(exc).__name__)

        # 3. Scanned / image-based / outlined PDF: run local offline OCR if PyMuPDF opened it
        if pymupdf_doc is not None:
            ocr_text = _ocr_pdf_pages(pymupdf_doc)
            if len(re.sub(r"\s+", "", ocr_text)) >= 15:
                combined = f"{native_text}\n{ocr_text}".strip() if native_text else ocr_text
                return combined, "ocr"

        # 4. Optional Gemini Vision fallback (works on PaaS even without local OCR!)
        vision_text = _gemini_vision_pdf_extract(raw_bytes)
        if len(re.sub(r"\s+", "", vision_text)) >= 15:
            return vision_text, "gemini_vision"

        if opened_by_any_reader:
            return native_text, "minimal"

        raise ResumeParsingError("Could not read this PDF file. It may be corrupted or malformed.")
    finally:
        if pymupdf_doc is not None:
            try:
                pymupdf_doc.close()
            except Exception:
                pass


def _extract_docx_text(raw_bytes: bytes) -> str:
    try:
        import docx

        document = docx.Document(io.BytesIO(raw_bytes))
        chunks = [p.text.strip() for p in document.paragraphs if p.text and p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text and cell.text.strip())
                if row_text:
                    chunks.append(row_text)
        text = "\n".join(chunks).strip()
        if not text:
            raise ResumeParsingError("No readable text was found inside this DOCX file.")
        return text
    except ResumeParsingError:
        raise
    except Exception as exc:
        raise ResumeParsingError("Could not read this DOCX file. It may be corrupted or not a valid .docx archive.") from exc
