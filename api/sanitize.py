"""
Export-boundary sanitization. These wrap tqs_export_service's return values /
inputs -- tqs_export_service.py itself is not modified.
"""
import copy
import csv
import io
from xml.sax.saxutils import escape as _xml_escape
from typing import Any, Dict, List

_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _sanitize_cell(value: Any) -> Any:
    if isinstance(value, str) and value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


def sanitize_csv_buffer(buf: io.StringIO) -> io.StringIO:
    """Re-writes a CSV buffer, prefixing any cell starting with = + - @ with a
    leading apostrophe so spreadsheet apps render it as text, not a formula."""
    buf.seek(0)
    rows = list(csv.reader(buf))

    out = io.StringIO()
    writer = csv.writer(out)
    for row in rows:
        writer.writerow([_sanitize_cell(cell) for cell in row])
    out.seek(0)
    return out


_PDF_TEXT_FIELDS = ("question_text", "answer_key", "sample_answer", "outcome_text", "learning_outcome")


def escape_questions_for_pdf(questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deep-copies each question with free-text fields XML-escaped, so ReportLab's
    Paragraph (which interprets a small XML markup dialect) can't be broken or
    misinterpret a stray '<', '>', or '&' in AI-generated or user-edited content."""
    escaped = []
    for q in questions:
        q2 = copy.deepcopy(q)
        for field in _PDF_TEXT_FIELDS:
            if q2.get(field) is not None:
                q2[field] = _xml_escape(str(q2[field]))
        if q2.get("choices"):
            q2["choices"] = [_xml_escape(str(c)) for c in q2["choices"]]
        escaped.append(q2)
    return escaped


def escape_text_for_pdf(value: str) -> str:
    """For standalone strings (course_name, exam_title, instructor_name, instructions)
    passed directly to tqs_export_service.export_to_pdf."""
    if value is None:
        return value
    return _xml_escape(str(value))
