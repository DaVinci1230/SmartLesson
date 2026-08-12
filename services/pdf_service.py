import logging
from typing import Literal

from PyPDF2 import PdfReader

from services.ai_service import GeminiConfig, extract_json_from_response
from services.exceptions import PDFParsingError

logger = logging.getLogger(__name__)

# Matches the model used elsewhere in the app (see services/tqs_service.py's question
# generation calls) so syllabus extraction stays on the same Gemini model as the rest
# of the pipeline.
GEMINI_MODEL = "gemini-3.6-flash"

MAX_PDF_PAGES = 15


def _extract_raw_text(pdf_file, max_pages: int = MAX_PDF_PAGES) -> str:
    """Read up to `max_pages` pages of a PDF and return concatenated extracted text.

    PyPDF2 stays the raw-text-extraction layer; all structuring now happens via Gemini
    (see extract_syllabus_details) instead of regex/heuristics against this text.
    """
    pdf_reader = PdfReader(pdf_file)
    pages_to_read = min(max_pages, len(pdf_reader.pages))
    text = ""
    for i in range(pages_to_read):
        page_text = pdf_reader.pages[i].extract_text()
        if page_text:
            text += page_text + "\n"
    return text


def _build_prompt(raw_text: str, exam_term: str) -> str:
    return f"""You are an expert academic assistant extracting structured information from a course syllabus.

Below is raw text extracted from a syllabus PDF (page-by-page text extraction, so table
columns may be interleaved and whitespace/line breaks may be irregular -- read past that).

EXAM TERM OF INTEREST: {exam_term}

SYLLABUS TEXT:
\"\"\"
{raw_text}
\"\"\"

YOUR TASK:
1. Extract these course metadata fields if present in the text:
   - course_code
   - course_title
   - semester (use one of "1st", "2nd", "Summer" if determinable, else "")
   - academic_year (e.g. "2024-2025")
   - instructor (instructor/professor name)
   - total_hours: total instructional hours for the course, as a number. Sum contact hours
     if the syllabus breaks them out per topic/week. Use 0 if not determinable from the text.
2. Extract the learning outcomes / objectives listed in the syllabus's learning plan section.
   - If the syllabus text distinguishes which outcomes belong to the Midterm portion of the
     course vs. the Final portion (e.g. a "Midterm Examination" marker splits the table into
     two halves), return ONLY the outcomes belonging to the "{exam_term}" portion:
     * "Midterm": outcomes covered from the start of the course up to the Midterm Examination.
     * "Final": outcomes covered after the Midterm Examination through the end of the course.
   - If the syllabus does NOT distinguish Midterm/Final sections, return all learning outcomes
     you can find, regardless of the requested exam term.
   - Each outcome must be a clean, complete statement -- no bullet characters, no stray
     fragments bled in from an adjacent table column (e.g. week numbers, "CO1" outcome codes,
     content/topic text).

IMPORTANT CONSTRAINTS:
- Return ONLY valid JSON -- no markdown code fences, no explanation before or after the JSON.
- Use "" for any text field you cannot determine, 0 for total_hours if not determinable, and
  [] for learning_outcomes if none are found.
- Do not invent information that is not present in the text.

OUTPUT FORMAT (STRICT JSON):
{{
  "course_code": "string",
  "course_title": "string",
  "semester": "string",
  "academic_year": "string",
  "instructor": "string",
  "total_hours": 0,
  "learning_outcomes": ["string", "..."]
}}"""


def _call_gemini(prompt: str, api_key: str) -> str:
    """Isolated so tests can monkeypatch this one seam to simulate Gemini failures/
    malformed output without touching the extraction/validation logic around it."""
    try:
        config = GeminiConfig(api_key)
        response = config.get_client().models.generate_content(model=GEMINI_MODEL, contents=prompt)
    except Exception as e:
        raise PDFParsingError(f"Gemini request failed while extracting syllabus details: {e}") from e

    response_text = response.text if hasattr(response, "text") else str(response)
    if not response_text or not response_text.strip():
        raise PDFParsingError("Gemini returned an empty response while extracting syllabus details.")
    return response_text


def _validate_extracted(data: dict) -> dict:
    """Defensive validation/coercion of Gemini's parsed JSON. Never trusts the model to
    have followed the requested schema exactly -- fills gaps and coerces types so callers
    always get a well-formed dict, or an explicit PDFParsingError."""
    if not isinstance(data, dict):
        raise PDFParsingError("Gemini did not return a JSON object for the syllabus extraction.")

    result = {
        "course_code": "",
        "course_title": "",
        "semester": "",
        "academic_year": "",
        "instructor": "",
        "total_hours": 0.0,
        "learning_outcomes": [],
    }

    for field in ("course_code", "course_title", "semester", "academic_year", "instructor"):
        value = data.get(field, "")
        result[field] = str(value).strip() if value is not None else ""

    total_hours = data.get("total_hours", 0)
    try:
        result["total_hours"] = float(total_hours) if total_hours not in (None, "") else 0.0
    except (TypeError, ValueError):
        logger.warning(f"Gemini returned a non-numeric total_hours ({total_hours!r}); defaulting to 0.")
        result["total_hours"] = 0.0

    outcomes = data.get("learning_outcomes", [])
    if isinstance(outcomes, list):
        result["learning_outcomes"] = [str(o).strip() for o in outcomes if str(o).strip()]
    else:
        logger.warning("Gemini returned learning_outcomes in an unexpected shape; treating as empty.")
        result["learning_outcomes"] = []

    return result


def extract_syllabus_details(
    pdf_file,
    exam_term: Literal["Midterm", "Final"] = "Midterm",
    api_key: str = None,
) -> dict:
    """
    Extract structured course details + learning outcomes from a PDF syllabus.

    PyPDF2 does raw text extraction (bounded to the first MAX_PDF_PAGES pages); Gemini
    structures that text into the fields below -- no regex/heuristic parsing.

    Parameters:
    - pdf_file: PDF file object
    - exam_term: "Midterm" or "Final" -- scopes which learning outcomes come back, if the
      syllabus text distinguishes them
    - api_key: Gemini API key (required)

    Returns a dict with: course_code, course_title, semester, academic_year, instructor,
    total_hours (float), learning_outcomes (list of str).

    Raises PDFParsingError if the PDF can't be read, has no extractable text, the Gemini
    call fails, or Gemini's response can't be parsed into valid JSON -- never silently
    returns an empty result.
    """
    if not api_key:
        raise PDFParsingError("Gemini API key is not configured; cannot extract syllabus details.")

    try:
        raw_text = _extract_raw_text(pdf_file)
    except Exception as e:
        raise PDFParsingError(f"Could not read PDF: {e}") from e

    if not raw_text.strip():
        raise PDFParsingError(
            "No extractable text found in the PDF (it may be a scanned/image-only document)."
        )

    prompt = _build_prompt(raw_text, exam_term)
    response_text = _call_gemini(prompt, api_key)

    try:
        parsed = extract_json_from_response(response_text)
    except ValueError:
        logger.error(f"Gemini syllabus extraction returned non-JSON output: {response_text[:300]!r}")
        raise PDFParsingError(
            "Gemini did not return valid structured data for this syllabus. "
            "Please try again or enter the course details manually."
        )

    return _validate_extracted(parsed)
