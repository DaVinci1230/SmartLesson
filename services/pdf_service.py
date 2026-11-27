import logging
from typing import Literal, Optional

from PyPDF2 import PdfReader

from core import config as _config
from services.ai_provider import AIProviderError, generate_json
from services.ai_schemas import SyllabusExtractionSchema
from services.exceptions import PDFParsingError

logger = logging.getLogger(__name__)

MAX_PDF_PAGES = 15

# Rough chars-per-token approximation (no tokenizer dependency) -- deliberately
# conservative so the budget under-estimates available space rather than risk
# overflowing num_ctx.
_CHARS_PER_TOKEN_ESTIMATE = 3.5

# Headings that mark the start of a syllabus's outcomes section, checked in
# order (earliest match in the text wins if several appear).
_OUTCOME_SECTION_KEYWORDS = (
    "intended learning outcome",
    "course learning outcome",
    "learning outcome",
    "course outcome",
    "objectives",
)


def _extract_raw_text(pdf_file, max_pages: int = MAX_PDF_PAGES) -> str:
    """Read up to `max_pages` pages of a PDF and return concatenated extracted text.

    PyPDF2 stays the raw-text-extraction layer; all structuring happens via the
    active AI provider (see extract_syllabus_details) instead of regex/heuristics
    against this text.
    """
    pdf_reader = PdfReader(pdf_file)
    pages_to_read = min(max_pages, len(pdf_reader.pages))
    text = ""
    for i in range(pages_to_read):
        page_text = pdf_reader.pages[i].extract_text()
        if page_text:
            text += page_text + "\n"
    return text


def _text_budget_chars(num_ctx: int) -> int:
    """How much raw syllabus text (in characters) fits alongside the prompt's
    own instructional text and the model's response, within num_ctx."""
    reserved_tokens = 600 + 2000  # prompt scaffolding + response budget
    available_tokens = max(num_ctx - reserved_tokens, 500)
    return int(available_tokens * _CHARS_PER_TOKEN_ESTIMATE)


def _select_syllabus_text(raw_text: str) -> str:
    """Gemini's context window is large enough that the full extracted text
    always fits -- this only actually trims anything when AI_PROVIDER=ollama,
    whose context window (OLLAMA_NUM_CTX) is far smaller. When trimming is
    needed, keeps a head slice (course metadata is usually on page 1) plus a
    window starting at the learning-outcomes heading, rather than blindly
    truncating from the end and risking cutting off exactly the section the
    extraction needs.
    """
    if _config.AI_PROVIDER != "ollama":
        return raw_text

    budget = _text_budget_chars(_config.OLLAMA_NUM_CTX)
    if len(raw_text) <= budget:
        return raw_text

    logger.info(
        f"Syllabus text ({len(raw_text)} chars) exceeds the ~{budget} char budget for "
        f"OLLAMA_NUM_CTX={_config.OLLAMA_NUM_CTX}; trimming with outcome-section priority."
    )

    lower_text = raw_text.lower()
    outcome_start = None
    for kw in _OUTCOME_SECTION_KEYWORDS:
        idx = lower_text.find(kw)
        if idx != -1 and (outcome_start is None or idx < outcome_start):
            outcome_start = idx

    if outcome_start is None:
        # No recognizable heading found -- fall back to keeping as much from
        # the start as the budget allows (no worse than the old behavior).
        return raw_text[:budget]

    metadata_budget = min(2000, budget // 4)
    head = raw_text[:metadata_budget]
    remaining_budget = budget - len(head)
    outcome_section = raw_text[outcome_start : outcome_start + remaining_budget]
    return head + "\n...\n" + outcome_section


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


def extract_syllabus_details(
    pdf_file,
    exam_term: Literal["Midterm", "Final"] = "Midterm",
    api_key: Optional[str] = None,
) -> dict:
    """
    Extract structured course details + learning outcomes from a PDF syllabus.

    PyPDF2 does raw text extraction (bounded to the first MAX_PDF_PAGES pages); the
    active AI provider (see services/ai_provider.py) structures that text into the
    fields below -- no regex/heuristic parsing.

    Parameters:
    - pdf_file: PDF file object
    - exam_term: "Midterm" or "Final" -- scopes which learning outcomes come back, if the
      syllabus text distinguishes them
    - api_key: provider API key, only meaningful when AI_PROVIDER=gemini

    Returns a dict with: course_code, course_title, semester, academic_year, instructor,
    total_hours (float), learning_outcomes (list of str).

    Raises PDFParsingError if the PDF can't be read, has no extractable text, or the AI
    provider fails/returns output that never becomes valid JSON (even after one retry) --
    never silently returns an empty result.
    """
    try:
        raw_text = _extract_raw_text(pdf_file)
    except Exception as e:
        raise PDFParsingError(f"Could not read PDF: {e}") from e

    if not raw_text.strip():
        raise PDFParsingError(
            "No extractable text found in the PDF (it may be a scanned/image-only document)."
        )

    raw_text = _select_syllabus_text(raw_text)
    prompt = _build_prompt(raw_text, exam_term)

    try:
        result = generate_json(
            prompt,
            SyllabusExtractionSchema,
            context={"kind": "syllabus_extraction"},
            api_key=api_key,
        )
    except AIProviderError as e:
        logger.error(f"Syllabus extraction failed: {e}")
        raise PDFParsingError(str(e)) from e

    return result.model_dump()
