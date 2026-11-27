"""
TQS (Test Question Sheet) Service Module

This module generates actual test questions from an exam blueprint (assigned slots).

Design Principles:
1. SLOT-BASED GENERATION: One question per slot (1:1 mapping guaranteed)
2. POINT PRESERVATION: Questions worth exactly what blueprint specifies (no redistribution)
3. TYPE ALIGNMENT: Question types match slot specifications (MCQ, Essay, etc.)
4. BLOOM ALIGNMENT: Question complexity matches cognitive level
5. METADATA PRESERVATION: All outcome/learning data preserved from slots
6. RUBRIC VALIDATION: Rubric points are always code-assigned (never trust model arithmetic)
7. TOS PROTECTION: Input TOS matrix never modified (read-only consumption)
8. PROVIDER-AGNOSTIC: All AI calls go through services/ai_provider.py -- this module
   never imports google.genai (or any provider SDK) directly.

Workflow:
    Assigned Slots (from Phase 2 soft-mapping)
         ↓
    Grouped by (type, bloom, outcome), sub-batched to AI_BATCH_SIZE
         ├─ Type-specific prompt generation
         ├─ ai_provider.generate_json() (provider + schema + retry-once live here)
         └─ Metadata enrichment
         ↓
    Collect all generated questions
         ↓
    Optional: Shuffle questions
         ↓
    Reassign question_number sequentially
         ↓
    Final TQS (1 question per slot)

Key Guarantees:
    ✅ Question count = Slot count (1:1 guaranteed)
    ✅ Points from slots preserved exactly (no modification)
    ✅ Question numbers sequential after shuffle (1, 2, 3, ...)
    ✅ Outcome text preserved (not paraphrased)
    ✅ Bloom level reflected in question complexity
    ✅ Type-specific fields present (choices for MCQ, rubric for Essay, etc.)
    ✅ All rubric totals equal the slot's points exactly (code-assigned, not model-assigned)
"""

import logging
import os
import random
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from services.ai_provider import AIInvalidResponseError, AIProviderError, generate_json
from services.ai_schemas import (
    AnswerKeyItemSchema,
    ConstructedResponseBatchItemSchema,
    ConstructedResponseSingleSchema,
    MCQItemSchema,
    ShortAnswerSingleSchema,
)
from services.question_type_service import normalize_question_type
from core import config as _config

# Set up logging
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Development mode flag - set to True to get full error messages
DEVELOPMENT_MODE = os.getenv('SMARTLESSON_DEV_MODE', 'False').lower() == 'true'


# =============================================================================
# GROUPING / SUB-BATCHING (unchanged -- provider-agnostic)
# =============================================================================

def group_slots_by_characteristics(slots: List[Dict[str, Any]]) -> Dict[Tuple, List[Dict[str, Any]]]:
    """
    Group slots by (question_type, bloom_level, learning_outcome).

    This reduces API calls from N (per slot) to G (per group).

    Args:
        slots: List of assigned slots

    Returns:
        Dictionary mapping (type, bloom, outcome) -> [slots with these characteristics]

    Example:
        Input: 50 slots
        Groups: 12 groups (e.g., 5 MCQ/Apply/Outcome1, 3 Essay/Evaluate/Outcome2, ...)
        API calls: 12 instead of 50
    """
    groups = {}

    for slot in slots:
        key = (
            slot.get("question_type", "MCQ"),
            slot.get("bloom_level", "Remember"),
            slot.get("outcome_text", "")
        )

        if key not in groups:
            groups[key] = []

        groups[key].append(slot)

    logger.info(f"Grouped {len(slots)} slots into {len(groups)} groups by characteristics")
    for key, group_slots in groups.items():
        qtype, bloom, outcome = key
        logger.debug(f"  Group: {qtype} / {bloom} / {str(outcome)[:40]}... ({len(group_slots)} slots)")

    return groups


def split_large_batches(groups: Dict[Tuple, List[Dict[str, Any]]], max_batch_size: int = 8) -> List[Tuple[Tuple, List[Dict[str, Any]]]]:
    """
    Split large groups into smaller sub-batches to avoid token limits and timeouts.

    Problem: When a group has many questions with the same characteristics,
    sending them all in one API call can exceed token limits, cause failures,
    or (for a small local model) overwhelm what it can reliably produce in one
    response.

    Solution: Split large groups into smaller batches (max_batch_size per batch).
    max_batch_size comes from AI_BATCH_SIZE (see generate_tqs) -- gemini/mock
    default to 8; ollama defaults to 1 (one question per call).

    Args:
        groups: Groups from group_slots_by_characteristics()
        max_batch_size: Maximum questions per API call

    Returns:
        List of (characteristics, batch_slots) tuples (flattened from groups)

    Example:
        Input: {(MCQ, Apply, OutcomeA): [20 slots], (Essay, Evaluate, OutcomeB): [4 slots]}
        Output: [(MCQ, Apply, OutcomeA, [8 slots]), (MCQ, Apply, OutcomeA, [8 slots]),
                 (MCQ, Apply, OutcomeA, [4 slots]), (Essay, Evaluate, OutcomeB, [4 slots])]
    """
    batches = []
    original_group_count = len(groups)

    for characteristics, group_slots in groups.items():
        qtype, bloom, outcome = characteristics
        group_size = len(group_slots)

        if group_size <= max_batch_size:
            # Small group - send as-is
            batches.append((characteristics, group_slots))
            logger.debug(f"  → Group {group_size} slots: single batch (≤{max_batch_size})")
        else:
            # Large group - split into smaller sub-batches
            sub_batch_count = (group_size + max_batch_size - 1) // max_batch_size  # Ceiling division
            logger.info(f"  ⚠️  Large group detected: {group_size} slots → splitting into {sub_batch_count} sub-batches")

            for i in range(0, group_size, max_batch_size):
                sub_batch = group_slots[i:i + max_batch_size]
                batches.append((characteristics, sub_batch))
                logger.debug(f"    → Sub-batch {(i // max_batch_size) + 1}/{sub_batch_count}: {len(sub_batch)} slots")

    total_questions = sum(len(batch[1]) for batch in batches)
    logger.info(f"Sub-batching complete: {original_group_count} groups → {len(batches)} batches ({total_questions} questions total)")

    return batches


# =============================================================================
# PROMPT BUILDERS -- one pair (batch, single) per canonical type. Text is
# unchanged from before the provider-abstraction migration; only the dedup
# clause in the batch builders and the parameterization are new.
# =============================================================================

def _dedup_clause(exclude_questions: Optional[List[str]]) -> str:
    if not exclude_questions:
        return ""
    listed = "\n".join(f"- {q}" for q in exclude_questions)
    return (
        "\n\nThese questions have ALREADY been generated for this exact outcome/Bloom "
        f"level/type combination. Do not repeat or paraphrase these questions:\n{listed}"
    )


def _mcq_batch_prompt(outcome: str, bloom_level: str, num_questions: int, exclude: Optional[List[str]]) -> str:
    return f"""Generate exactly {num_questions} MULTIPLE CHOICE questions for the following learning outcome:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Multiple Choice (4 options each)
Points per question: 1 point

Requirements:
1. Generate EXACTLY {num_questions} questions
2. Each question must be distinct from others
3. Each question includes 4 options (A, B, C, D) with only one correct answer
4. Distractors are plausible but clearly incorrect
5. Cognitive complexity matches {bloom_level} level
6. All questions align with the learning outcome

CRITICAL: Return output as a STRICT JSON array (no markdown, no code blocks, just raw JSON):
[
  {{
    "question_text": "...",
    "choices": ["A) ...", "B) ...", "C) ...", "D) ..."],
    "correct_answer": "B"
  }},
  {{
    "question_text": "...",
    "choices": ["A) ...", "B) ...", "C) ...", "D) ..."],
    "correct_answer": "A"
  }}
  ...
]

Return ONLY the JSON array, with NO other text.{_dedup_clause(exclude)}"""


def _short_answer_batch_prompt(outcome: str, bloom_level: str, num_questions: int, exclude: Optional[List[str]]) -> str:
    return f"""Generate exactly {num_questions} SHORT ANSWER assessment questions for:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Short Answer
Points per question: 1 point

Requirements:
1. Generate EXACTLY {num_questions} distinct questions
2. Each question prompts a brief written response (1-3 sentences)
3. Include answer key for each question
4. Cognitive complexity matches {bloom_level} level

CRITICAL: Return output as a STRICT JSON array:
[
  {{
    "question_text": "...",
    "answer_key": "..."
  }},
  {{
    "question_text": "...",
    "answer_key": "..."
  }}
  ...
]

Return ONLY the JSON array, with NO other text.{_dedup_clause(exclude)}"""


def _essay_batch_prompt(outcome: str, bloom_level: str, num_questions: int, exclude: Optional[List[str]]) -> str:
    return f"""Generate exactly {num_questions} ESSAY assessment questions for:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Essay
Points per question: 1 point

Requirements:
1. Generate EXACTLY {num_questions} distinct essay questions
2. Each requires comprehensive written response (2-3 paragraphs)
3. Include sample answer for each
4. Cognitive complexity matches {bloom_level} level

CRITICAL: Return output as a STRICT JSON array:
[
  {{
    "question_text": "...",
    "sample_answer": "..."
  }},
  {{
    "question_text": "...",
    "sample_answer": "..."
  }}
  ...
]

Return ONLY the JSON array, with NO other text.{_dedup_clause(exclude)}"""


def _problem_solving_batch_prompt(outcome: str, bloom_level: str, num_questions: int, exclude: Optional[List[str]]) -> str:
    return f"""Generate exactly {num_questions} PROBLEM SOLVING assessment questions for:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Problem Solving
Points per question: 1 point

Requirements:
1. Generate EXACTLY {num_questions} distinct problem scenarios
2. Each should be realistically solvable
3. Include sample solution for each
4. Cognitive complexity matches {bloom_level} level

CRITICAL: Return output as a STRICT JSON array:
[
  {{
    "question_text": "...",
    "sample_answer": "Step 1: ... Step 2: ..."
  }},
  {{
    "question_text": "...",
    "sample_answer": "Step 1: ... Step 2: ..."
  }}
  ...
]

Return ONLY the JSON array, with NO other text.{_dedup_clause(exclude)}"""


def _drawing_batch_prompt(outcome: str, bloom_level: str, num_questions: int, exclude: Optional[List[str]]) -> str:
    return f"""Generate exactly {num_questions} DRAWING/VISUAL assessment questions for:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Drawing/Visual
Points per question: 1 point

Requirements:
1. Generate EXACTLY {num_questions} distinct drawing/visual questions
2. Questions ask student to create diagram or visual representation
3. Be specific about what to draw
4. Include description of expected response
5. Cognitive complexity matches {bloom_level} level

CRITICAL: Return output as a STRICT JSON array:
[
  {{
    "question_text": "...",
    "sample_answer": "Should include: ..."
  }},
  {{
    "question_text": "...",
    "sample_answer": "Should include: ..."
  }}
  ...
]

Return ONLY the JSON array, with NO other text.{_dedup_clause(exclude)}"""


def _identification_batch_prompt(outcome: str, bloom_level: str, num_questions: int, exclude: Optional[List[str]]) -> str:
    return f"""Generate exactly {num_questions} IDENTIFICATION assessment questions for:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Identification (a specific term, name, concept, or object)
Points per question: 1 point

Requirements:
1. Generate EXACTLY {num_questions} distinct questions
2. Each question asks the student to identify or name a specific term, concept, formula, part, or object
3. The expected answer is short and precise (a single word, phrase, or name) -- not a sentence
4. Include the exact expected answer for each question
5. Cognitive complexity matches {bloom_level} level
6. All questions align with the learning outcome

CRITICAL: Return output as a STRICT JSON array:
[
  {{
    "question_text": "...",
    "answer_key": "..."
  }},
  {{
    "question_text": "...",
    "answer_key": "..."
  }}
  ...
]

Return ONLY the JSON array, with NO other text.{_dedup_clause(exclude)}"""


_BATCH_SPECS = {
    "mcq": (_mcq_batch_prompt, MCQItemSchema),
    "short_answer": (_short_answer_batch_prompt, AnswerKeyItemSchema),
    "essay": (_essay_batch_prompt, ConstructedResponseBatchItemSchema),
    "problem_solving": (_problem_solving_batch_prompt, ConstructedResponseBatchItemSchema),
    "drawing_diagram": (_drawing_batch_prompt, ConstructedResponseBatchItemSchema),
    "identification": (_identification_batch_prompt, AnswerKeyItemSchema),
}


def _mcq_single_prompt(outcome: str, bloom_level: str, points: float) -> str:
    return f"""Generate an assessment question based on the following:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Multiple Choice (4 options)
Points: {points}

Requirements:
1. Question text should be clear and unambiguous
2. Provide exactly 4 answer choices (A, B, C, D)
3. One choice is correct
4. Distractors should be plausible but clearly incorrect
5. Cognitive complexity should match {bloom_level} level

Return ONLY a JSON object with this structure:
{{
  "question_text": "...",
  "choices": ["A) ...", "B) ...", "C) ...", "D) ..."],
  "correct_answer": "B"
}}

Make the question challenging but fair."""


def _short_answer_single_prompt(outcome: str, bloom_level: str, points: float, needs_rubric: bool) -> str:
    rubric_instruction = ""
    if needs_rubric:
        rubric_instruction = f"""RUBRIC: Since this is worth {points} points, provide a rubric with 2-4 scoring
criteria. Return ONLY the criteria descriptions -- do NOT assign points to them, the
system assigns points itself."""

    rubric_field = (
        '"rubric": {"criteria": ["descriptor 1", "descriptor 2"]}' if needs_rubric else '"rubric": null'
    )

    return f"""Generate a short answer assessment question based on:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Short Answer
Points: {points}

{rubric_instruction}

Requirements:
1. Question text should prompt a brief written response (1-3 sentences)
2. Provide a concise answer key (the correct answer)
3. Cognitive complexity matches {bloom_level} level

Return ONLY valid JSON with this structure:
{{
  "question_text": "...",
  "answer_key": "...",
  {rubric_field}
}}"""


def _essay_single_prompt(outcome: str, bloom_level: str, points: float) -> str:
    return f"""Generate an essay assessment question based on:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Essay (requires comprehensive written response)
Points: {points}

Requirements:
1. Question text should prompt an extended written response (2-3 paragraphs)
2. Include a sample/model answer (2-3 paragraphs)
3. Provide 2-4 rubric criteria descriptions -- do NOT assign points to them, the system
   assigns points itself
4. Cognitive complexity matches {bloom_level} level

Return ONLY valid JSON:
{{
  "question_text": "...",
  "sample_answer": "...",
  "rubric": {{"criteria": ["descriptor 1", "descriptor 2", "descriptor 3"]}}
}}"""


def _problem_solving_single_prompt(outcome: str, bloom_level: str, points: float) -> str:
    return f"""Generate a problem-solving assessment question based on:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Problem Solving
Points: {points}

Requirements:
1. Present a realistic problem scenario
2. Question asks student to solve or show work
3. Provide a sample solution with steps
4. Provide 2-4 rubric criteria descriptions evaluating problem-solving process and
   correctness -- do NOT assign points to them, the system assigns points itself
5. Cognitive complexity matches {bloom_level} level

Return ONLY valid JSON:
{{
  "question_text": "...",
  "sample_answer": "Step 1: ... Step 2: ... etc",
  "rubric": {{"criteria": ["Understanding the problem: ...", "Solution approach: ...", "Accuracy: ..."]}}
}}"""


def _drawing_single_prompt(outcome: str, bloom_level: str, points: float) -> str:
    return f"""Generate a drawing/visual assessment question based on:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Drawing/Visual (student creates diagram/drawing)
Points: {points}

Requirements:
1. Question asks student to draw, diagram, or create visual representation
2. Be specific about what to draw and what should be included
3. Provide a description of what a complete response should include
4. Provide 2-4 rubric criteria descriptions for evaluating the drawing -- do NOT assign
   points to them, the system assigns points itself
5. Cognitive complexity matches {bloom_level} level

Return ONLY valid JSON:
{{
  "question_text": "...",
  "sample_answer": "A diagram should include: 1. ... 2. ... 3. ...",
  "rubric": {{"criteria": ["Completeness of diagram: ...", "Accuracy of labels/components: ...", "Clear organization: ..."]}}
}}"""


def _identification_single_prompt(outcome: str, bloom_level: str, points: float) -> str:
    return f"""Generate an identification assessment question based on:

Learning Outcome: {outcome}
Bloom Level: {bloom_level}
Question Type: Identification (a specific term, name, concept, or object)
Points: {points}

Requirements:
1. Question text should ask the student to identify or name a specific term, concept, formula, part, or object
2. The expected answer is short and precise (a single word, phrase, or name) -- not a sentence
3. Provide the exact expected answer
4. Cognitive complexity should match {bloom_level} level

Return ONLY a JSON object with this structure:
{{
  "question_text": "...",
  "answer_key": "..."
}}

Make the question challenging but fair."""


# =============================================================================
# RUBRIC POINTS -- the model returns descriptors only (see ai_schemas.py's
# RubricDescriptorsSchema); code assigns points so they always sum exactly to
# the slot's points. Never trust model arithmetic.
# =============================================================================

def _assign_rubric_points(criteria: List[str], total_points: float) -> Dict[str, Any]:
    n = len(criteria)
    base = round(total_points / n, 2)
    points = [base] * n
    remainder = round(total_points - base * n, 2)
    points[0] = round(points[0] + remainder, 2)
    return {
        "criteria": [{"descriptor": c, "points": p} for c, p in zip(criteria, points)],
        "total_points": total_points,
    }


# =============================================================================
# BATCH GENERATION
# =============================================================================

def generate_batch_questions(
    batch_slots: List[Dict[str, Any]],
    api_key: str,
    exclude_questions: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Generate multiple test questions from a batch of slots with same characteristics.

    Instead of N API calls (one per slot), makes 1 API call requesting N questions
    (N is capped by AI_BATCH_SIZE upstream -- see generate_tqs/split_large_batches;
    for Ollama that's 1, i.e. effectively one-question-per-call).

    Args:
        batch_slots: List of slots with same (question_type, bloom_level, outcome_text)
        api_key: Provider API key (meaningful only for AI_PROVIDER=gemini)
        exclude_questions: question_text values already generated for this exact
            (type, bloom, outcome) group in an earlier sub-batch of the same call --
            injected into the prompt so a small model sub-batched down to size 1
            doesn't repeat itself across calls.

    Returns:
        List of generated questions (one per input slot), or [] if generation
        failed or returned the wrong count (the caller's retry loop handles both).
    """
    if not batch_slots:
        return []

    question_type = batch_slots[0].get("question_type", "MCQ")
    bloom_level = batch_slots[0].get("bloom_level", "Remember")
    outcome = batch_slots[0].get("outcome_text", "")
    num_questions = len(batch_slots)

    # Prompt selection below branches on the canonical id, not the raw label --
    # `question_type` (the raw label, e.g. "Multiple Choice (MCQ)") is still
    # what gets stamped onto the returned question's type/question_type
    # fields further down, preserving the existing external contract.
    canonical_type = normalize_question_type(question_type)

    logger.info(f"Generating batch of {num_questions} {question_type} questions at {bloom_level} level")
    logger.debug(f"Learning Outcome: {outcome[:60]}...")

    spec = _BATCH_SPECS.get(canonical_type)
    if spec is None:
        logger.error(f"Unknown question type for batch: {question_type!r} (normalized: {canonical_type!r})")
        return []

    prompt_builder, item_schema = spec
    prompt = prompt_builder(outcome, bloom_level, num_questions, exclude_questions)

    try:
        items = generate_json(
            prompt,
            List[item_schema],
            context={
                "kind": canonical_type,
                "slot_ids": [s.get("slot_id") for s in batch_slots],
                "rubric": False,
            },
            api_key=api_key,
        )
    except AIInvalidResponseError as e:
        logger.error(f"Batch generation returned invalid output: {e}")
        return []
    # AIProviderError subclasses other than AIInvalidResponseError (unreachable,
    # timeout, auth, rate limit, OOM) propagate -- the caller's retry-with-backoff
    # loop catches them the same way it always has.

    if len(items) != num_questions:
        logger.error(
            f"❌ BATCH QUESTION COUNT MISMATCH! Expected: {num_questions}, got: {len(items)}. "
            f"This indicates the provider did not return the requested number of questions."
        )
        return []

    generated_questions = []
    for item, slot in zip(items, batch_slots):
        data = item.model_dump()
        question = {
            "question_number": 0,  # Assigned later
            "slot_id": slot.get("slot_id"),
            "outcome_id": slot.get("outcome_id", 0),
            "outcome_text": outcome,
            # REQUIRED: Include both field name variants for compatibility
            "type": question_type,
            "question_type": question_type,
            "bloom": bloom_level,
            "bloom_level": bloom_level,
            "learning_outcome": outcome,
            "points": slot.get("points", 1),  # Use actual points from slot
            "generated_at": datetime.now().isoformat(),
            **data,
        }
        generated_questions.append(question)

    logger.info(f"✓ Successfully generated {len(generated_questions)} questions from batch")
    return generated_questions


# =============================================================================
# SINGLE-QUESTION GENERATION (used by the regenerate-one-question endpoint)
# =============================================================================

_SINGLE_QUESTION_SPECS = {
    # canonical_type -> (prompt_builder, schema, rubric_mode)
    # rubric_mode: False (never), True (always), "conditional" (only if points > 3).
    # short_answer's prompt_builder is None here because it needs the extra
    # `needs_rubric` argument _short_answer_single_prompt takes -- built specially
    # in generate_question() below instead of through this uniform dispatch.
    "mcq": (_mcq_single_prompt, MCQItemSchema, False),
    "short_answer": (None, ShortAnswerSingleSchema, "conditional"),
    "essay": (_essay_single_prompt, ConstructedResponseSingleSchema, True),
    "problem_solving": (_problem_solving_single_prompt, ConstructedResponseSingleSchema, True),
    "drawing_diagram": (_drawing_single_prompt, ConstructedResponseSingleSchema, True),
    "identification": (_identification_single_prompt, AnswerKeyItemSchema, False),
}


def generate_question(slot: Dict[str, Any], api_key: str) -> Optional[Dict[str, Any]]:
    """
    Generate a single test question for a given slot via the active AI provider.

    This is the core single-question generation function that:
    1. Builds a type-specific prompt
    2. Calls the active provider (services/ai_provider.py) with the expected schema
    3. Assigns rubric points in code (never trusts model-returned points)
    4. Returns an enriched question with metadata

    Args:
        slot: Dictionary containing:
            - outcome_id: Identifier for learning outcome
            - outcome_text: Text of learning outcome
            - bloom_level: Bloom's taxonomy level
            - question_type: Question type (MCQ, Short Answer, Essay, Problem Solving, Drawing)
            - points: Point value for this question

        api_key: Provider API key (meaningful only for AI_PROVIDER=gemini)

    Returns:
        Dictionary with generated question and metadata, or None if generation fails
        with an invalid-output error (the caller may retry). Connection/timeout/auth/
        rate-limit/OOM errors propagate as AIProviderError subclasses instead.
    """
    question_type = slot.get("question_type", "MCQ")
    bloom_level = slot.get("bloom_level", "Remember")
    outcome = slot.get("outcome_text", "")
    points = slot.get("points", 1)
    outcome_id = slot.get("outcome_id", "?")

    # See generate_batch_questions() for why this normalizes: prompt
    # selection branches on the canonical id, but `question_type` (the
    # raw label) is still what gets stamped onto the returned question.
    canonical_type = normalize_question_type(question_type)

    logger.debug(f"[DEBUG] Processing slot {outcome_id}: type={question_type} bloom={bloom_level} points={points}")
    logger.info(f"Generating {question_type} for outcome: {outcome[:50]}...")

    spec = _SINGLE_QUESTION_SPECS.get(canonical_type)
    if spec is None:
        logger.error(f"Unknown question type: {question_type!r} (normalized: {canonical_type!r})")
        return None

    prompt_builder, schema, rubric_mode = spec
    needs_rubric = rubric_mode is True or (rubric_mode == "conditional" and points > 3)

    if canonical_type == "short_answer":
        prompt = _short_answer_single_prompt(outcome, bloom_level, points, needs_rubric)
    else:
        prompt = prompt_builder(outcome, bloom_level, points)

    try:
        parsed = generate_json(
            prompt,
            schema,
            context={"kind": canonical_type, "slot_ids": [slot.get("slot_id")], "rubric": needs_rubric},
            api_key=api_key,
        )
    except AIInvalidResponseError as e:
        logger.error(f"Failed to generate {canonical_type} question: {e}")
        return None
    # Other AIProviderError subclasses propagate to the caller.

    data = parsed.model_dump()
    rubric = data.pop("rubric", None)
    if rubric is not None:
        data["rubric"] = _assign_rubric_points(rubric["criteria"], points)

    question = {
        "question_number": 0,  # Will be assigned later
        "slot_id": slot.get("slot_id"),
        "outcome_id": slot.get("outcome_id", 0),
        "outcome_text": outcome,
        # REQUIRED: Include both field name variants for compatibility
        "type": question_type,
        "question_type": question_type,
        "bloom": bloom_level,
        "bloom_level": bloom_level,
        "learning_outcome": outcome,
        "points": points,
        "generated_at": datetime.now().isoformat(),
        **data,
    }

    logger.info(f"✓ {canonical_type} generated successfully")
    return question


def generate_tqs(
    assigned_slots: List[Dict[str, Any]],
    api_key: str = None,
    shuffle: bool = True,
    original_total_items: Optional[int] = None
) -> List[Dict[str, Any]]:
    """
    Generate complete Test Question Sheet from exam blueprint slots.

    This is the main public function that orchestrates TQS generation:
    1. Validate all input slots
    2. For each slot, generate one question via the active AI provider (with batching)
    3. Collect all generated questions
    4. Optionally shuffle the questions
    5. Reassign question_number sequentially
    6. Verify and return final TQS

    Args:
        assigned_slots: List of slots from soft-mapping (Phase 2 output)
            Each slot must have:
            - outcome_id, outcome_text, bloom_level, question_type, points

        api_key: Provider API key (meaningful only for AI_PROVIDER=gemini; if None,
            the active provider falls back to its own configured default, e.g.
            GEMINI_API_KEY)

        shuffle: Boolean, whether to shuffle questions (default True)

        original_total_items: The size of the FULL exam this call's slots
            belong to, if `assigned_slots` is only a subset (e.g. a
            generate-missing retry re-attempting just the questions that
            failed last time). The missing-question abort threshold below
            is judged against this number, not len(assigned_slots) -- so
            retrying 1 of 20 originally-missing slots and having it fail
            again is judged as "5% of the exam", not "100% of this call",
            and doesn't spuriously trigger a hard abort. Defaults to
            len(assigned_slots) when omitted, i.e. no behavior change for
            a normal (non-retry) full-batch call.

    Returns:
        List of dictionaries, each representing a complete test question
        with all metadata and type-specific fields.

    Key Guarantees:
        ✅ Output length = Input length (1:1 slot-to-question mapping)
        ✅ Points preserved exactly from slots
        ✅ Question types match slot specifications
        ✅ Bloom levels reflected in complexity
        ✅ All required fields present
        ✅ All rubrics code-assigned to sum exactly to points

    Raises:
        ValueError: If slots invalid
        RuntimeError: If too many questions fail to generate
        services.ai_provider.AIProviderError: Provider unreachable/timeout/auth/etc
    """

    logger.info(f"Starting TQS generation for {len(assigned_slots)} slots")
    logger.info(f"Shuffle: {shuffle}")
    logger.debug(f"Development mode: {DEVELOPMENT_MODE}")

    # =========================================================================
    # PHASE 0: VALIDATE INPUT SLOTS
    # =========================================================================
    logger.info("Validating assigned slots...")

    # Check if assigned_slots is valid
    if not assigned_slots or not isinstance(assigned_slots, list):
        error_msg = f"Invalid assigned_slots: expected non-empty list, received {type(assigned_slots).__name__}"
        logger.error(error_msg)
        raise ValueError(error_msg)

    # Convert AssignedSlot objects to dictionaries if needed
    converted_slots = []
    for slot in assigned_slots:
        if hasattr(slot, 'to_dict') and callable(getattr(slot, 'to_dict')):
            # Convert object to dictionary
            converted_slots.append(slot.to_dict())
        else:
            # Already a dictionary
            converted_slots.append(slot)
    assigned_slots = converted_slots

    logger.debug(f"Converted {len(assigned_slots)} slots to dictionary format")

    # Validate each slot
    required_fields = ['outcome_id', 'outcome_text', 'bloom_level', 'question_type', 'points']
    for idx, slot in enumerate(assigned_slots):
        if not isinstance(slot, dict):
            error_msg = f"Slot {idx} is not a dictionary: {type(slot)}"
            logger.error(error_msg)
            raise ValueError(error_msg)

        missing_fields = [f for f in required_fields if f not in slot]
        if missing_fields:
            error_msg = f"Slot {idx} missing fields: {missing_fields}"
            logger.error(error_msg)
            raise ValueError(error_msg)

        # Validate field values
        if not slot.get('outcome_text') or not str(slot.get('outcome_text')).strip():
            error_msg = f"Slot {idx}: outcome_text is empty"
            logger.error(error_msg)
            raise ValueError(error_msg)

        if slot.get('bloom_level') not in ['Remember', 'Understand', 'Apply', 'Analyze', 'Evaluate', 'Create']:
            error_msg = f"Slot {idx}: invalid bloom_level '{slot.get('bloom_level')}'"
            logger.error(error_msg)
            raise ValueError(error_msg)

        if not isinstance(slot.get('points'), (int, float)) or slot.get('points') <= 0:
            error_msg = f"Slot {idx}: points must be positive number, got {slot.get('points')}"
            logger.error(error_msg)
            raise ValueError(error_msg)

    logger.info(f"✓ All {len(assigned_slots)} slots validated successfully")

    # Log sample slots for debugging
    logger.info(f"Sample slots (first 3):")
    for idx, slot in enumerate(assigned_slots[:3]):
        logger.info(
            f"  Slot {idx}: outcome={str(slot.get('outcome_text', ''))[:40]}... "
            f"bloom={slot.get('bloom_level')} type={slot.get('question_type')} points={slot.get('points')}"
        )

    # =========================================================================
    # PHASE 1: GROUP SLOTS AND GENERATE QUESTIONS (using batch API calls)
    # =========================================================================

    logger.info("="*80)
    logger.info("PHASE 1: Batch Generation (reduced API calls)")
    logger.info("="*80)

    # Store expected count BEFORE generation - THIS IS CRITICAL FOR DEBUGGING
    expected_question_count = len(assigned_slots)
    # Denominator for the missing-question abort threshold further down --
    # the full exam size when this call is a partial retry, or just this
    # call's own count otherwise (see original_total_items docstring above).
    total_for_threshold = original_total_items if original_total_items is not None else expected_question_count
    logger.info(f"📊 EXPECTED QUESTIONS: {expected_question_count} (from {expected_question_count} slots)")
    logger.info(f"📊 EXPECTED TOTAL POINTS: {sum(s.get('points', 1) for s in assigned_slots)}")

    logger.info(f"Grouping {len(assigned_slots)} slots by characteristics...")

    # Group slots by (question_type, bloom_level, learning_outcome)
    groups = group_slots_by_characteristics(assigned_slots)

    logger.info(f"Created {len(groups)} groups for batch generation")

    # =====================================================================
    # SUB-BATCH LARGE GROUPS
    # =====================================================================
    # AI_BATCH_SIZE caps questions per API call: gemini/mock keep today's
    # default of 8; ollama defaults to 1 (one question per call -- see
    # core/config.py). This also means every sub-batch of a group beyond
    # the first needs the dedup clause (exclude_by_characteristics below)
    # so a small model doesn't repeat itself across calls for the same group.
    effective_batch_size = _config.AI_BATCH_SIZE if _config.AI_BATCH_SIZE is not None else 8
    logger.info(f"Optimizing batches (max {effective_batch_size} questions per call)...")
    batches = split_large_batches(groups, max_batch_size=effective_batch_size)

    logger.info(f"Total API calls needed: {len(batches)} (grouped + sub-batched)")

    # Generate questions for each batch with RETRY LOGIC
    generated_questions = []
    failed_groups = []
    MAX_RETRIES = 2
    # Tracks question_text already generated per (type, bloom, outcome) group,
    # across sub-batches of that SAME group, so later sub-batches can be told
    # not to repeat them (decision: one-question-per-call for Ollama needs this
    # to avoid duplicate questions within a group).
    exclude_by_characteristics: Dict[Tuple, List[str]] = {}

    for batch_num, (characteristics, batch_slots) in enumerate(batches, 1):
        qtype, bloom, outcome = characteristics
        num_slots = len(batch_slots)

        logger.info(f"\n[Batch {batch_num}/{len(batches)}] {qtype} / {bloom} / {str(outcome)[:40]}...")
        logger.info(f"  Expected questions: {num_slots} (sub-batch of group)")

        batch_questions = None
        last_error = None
        exclude_questions = exclude_by_characteristics.get(characteristics)

        # Retry loop with exponential backoff
        for retry_attempt in range(MAX_RETRIES + 1):
            try:
                # Generate all questions in this batch with ONE API call
                batch_questions = generate_batch_questions(batch_slots, api_key, exclude_questions=exclude_questions)

                if not batch_questions:
                    last_error = "generate_batch_questions returned empty list"
                    logger.warning(f"  ⚠️  Attempt {retry_attempt + 1}/{MAX_RETRIES + 1}: Got 0 questions (expected {num_slots})")
                    if retry_attempt < MAX_RETRIES:
                        wait_time = 2 ** retry_attempt
                        logger.info(f"  ⏳ Waiting {wait_time}s before retry...")
                        time.sleep(wait_time)
                    continue

                # CHECK: Verify we got the expected number of questions
                if len(batch_questions) != num_slots:
                    last_error = f"Expected {num_slots} questions, got {len(batch_questions)}"
                    logger.error(f"  ❌ Attempt {retry_attempt + 1}/{MAX_RETRIES + 1}: {last_error} - THIS IS A BUG!")
                    if retry_attempt < MAX_RETRIES:
                        wait_time = 2 ** retry_attempt
                        logger.info(f"  ⏳ Waiting {wait_time}s before retry...")
                        time.sleep(wait_time)
                    continue

                # Success!
                logger.info(f"  ✓ Generated {len(batch_questions)} questions")
                generated_questions.extend(batch_questions)
                exclude_by_characteristics.setdefault(characteristics, []).extend(
                    q["question_text"] for q in batch_questions if q.get("question_text")
                )
                break

            except Exception as e:
                error_msg = f"{type(e).__name__}: {str(e)}"
                last_error = error_msg
                logger.warning(f"  ⚠️  Attempt {retry_attempt + 1}/{MAX_RETRIES + 1}: {error_msg}")
                if retry_attempt < MAX_RETRIES:
                    wait_time = 2 ** retry_attempt
                    logger.info(f"  ⏳ Waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                if DEVELOPMENT_MODE:
                    logger.exception("Full traceback:")

        # After all retries, check if batch succeeded
        if batch_questions is None or len(batch_questions) != num_slots:
            failed_groups.append((characteristics, batch_slots, last_error))
            logger.error(f"  ✗ BATCH FAILED after {MAX_RETRIES + 1} attempts")

    # Convert failed_groups to failed_slots format for compatibility
    failed_slots = []
    for characteristics, batch_slots, error_msg in failed_groups:
        for slot_idx, slot in enumerate(batch_slots, 1):
            failed_slots.append((slot_idx, slot, error_msg))

    # Report generation results
    logger.info(f"\n" + "="*80)
    logger.info(f"GENERATION RESULTS (after all retries):")
    logger.info(f"="*80)
    logger.info(f"  Expected: {expected_question_count} questions")
    logger.info(f"  Generated: {len(generated_questions)} questions")
    logger.info(f"  Missing: {expected_question_count - len(generated_questions)} questions")
    logger.info(f"  Failed batches: {len(failed_groups)}")

    if len(generated_questions) != expected_question_count:
        logger.error(f"\n🔥 WARNING: Question count MISMATCH!")
        logger.error(f"   Expected: {expected_question_count}")
        logger.error(f"   Got: {len(generated_questions)}")
        logger.error(f"   Missing: {expected_question_count - len(generated_questions)}")

    if failed_slots:
        logger.error(f"\n❌ CRITICAL: {len(failed_slots)} questions were NOT generated:")
        for slot_idx, slot, error in failed_slots[:10]:
            outcome_text = str(slot.get('outcome_text', 'N/A'))[:40]
            logger.error(
                f"  - Slot {slot_idx}: {slot.get('question_type')} / {slot.get('bloom_level')} / {outcome_text}... ({error})"
            )

        if len(failed_slots) > 10:
            logger.error(f"  ... and {len(failed_slots) - 10} more missing questions")

        # Whether this is "too incomplete to proceed" is decided once, in
        # one place, by the missing-percentage safety check in PHASE 4 below
        # (judged against total_for_threshold, not just this call's own
        # batch) -- not here. A separate unconditional "0 generated in this
        # call = always abort" rule used to live here, but that made a
        # small generate-missing retry batch (e.g. 1 of 20 originally
        # missing) abort on ANY failure, regardless of how small a slice
        # of the overall exam it represented.
        if len(generated_questions) == 0:
            logger.error(
                f"Generated 0/{len(assigned_slots)} questions in this call. "
                f"First error: {failed_slots[0][2] if failed_slots else 'Unknown'}"
            )
        else:
            logger.warning(f"\n⚠️  WARNING: Continuing with {len(generated_questions)}/{expected_question_count} questions (INCOMPLETE!)")

    # =========================================================================
    # PHASE 2: SHUFFLE (optional)
    # =========================================================================
    if shuffle:
        logger.info("Shuffling questions...")
        random.shuffle(generated_questions)

    # =========================================================================
    # PHASE 3: REASSIGN QUESTION_NUMBER SEQUENTIALLY
    # =========================================================================
    logger.info("Assigning sequential question numbers...")
    for idx, question in enumerate(generated_questions, 1):
        question["question_number"] = idx

    # =========================================================================
    # PHASE 4: VERIFICATION & SAFETY CHECKS (CRITICAL)
    # =========================================================================
    logger.info(f"\n" + "="*80)
    logger.info("PHASE 4: FINAL VERIFICATION & SAFETY CHECKS")
    logger.info(f"="*80)

    # CRITICAL SAFETY CHECK #1: Question count must match
    logger.info(f"Checking question count: {len(generated_questions)} vs expected {expected_question_count}")

    count_mismatch = len(generated_questions) != expected_question_count
    if count_mismatch:
        missing_count = expected_question_count - len(generated_questions)
        logger.error(f"\n🔥 CRITICAL MISMATCH DETECTED!")
        logger.error(f"   Expected: {expected_question_count} questions")
        logger.error(f"   Generated: {len(generated_questions)} questions")
        logger.error(f"   MISSING: {missing_count} questions")
        logger.error(f"\nThis indicates {missing_count} questions were lost during generation.")
    else:
        logger.info(f"✓ Question count matches: {len(generated_questions)} == {expected_question_count}")

    # CRITICAL SAFETY CHECK #2: Total points must match
    expected_total_points = sum(s.get('points', 1) for s in assigned_slots)
    actual_total_points = sum(q.get('points', 1) for q in generated_questions)
    logger.info(f"Checking total points: {actual_total_points} vs expected {expected_total_points}")

    points_mismatch = actual_total_points != expected_total_points
    if points_mismatch:
        logger.warning(f"Points mismatch: expected {expected_total_points}, got {actual_total_points}")
    else:
        logger.info(f"✓ Total points matches: {actual_total_points} == {expected_total_points}")

    # Verify sequential numbering
    question_numbers = [q["question_number"] for q in generated_questions]
    expected_numbers = list(range(1, len(generated_questions) + 1))
    if question_numbers != expected_numbers:
        logger.error("Questions are NOT numbered sequentially!")
    else:
        logger.info(f"✓ Questions numbered sequentially: 1-{len(generated_questions)}")

    # Log validation summary
    logger.info(f"\n" + "-"*80)
    logger.info(f"FINAL VERIFICATION SUMMARY:")
    logger.info(f"-"*80)
    logger.info(f"  Questions: {len(generated_questions)}/{expected_question_count} ({'✓ MATCH' if not count_mismatch else f'✗ MISMATCH ({missing_count} missing)'})")
    logger.info(f"  Total Points: {actual_total_points}/{expected_total_points} ({'✓ MATCH' if not points_mismatch else '✗ MISMATCH'})")
    logger.info(f"  Question types: {len(set(q.get('question_type') for q in generated_questions))} types")
    logger.info(f"  Bloom levels: {len(set(q.get('bloom_level') for q in generated_questions))} levels")
    logger.info(f"-"*80)

    # Validate all required fields are present
    logger.info("Validating all questions have required metadata...")

    # ===== SAFETY CHECK: Count mismatch handling =====
    # missing_pct is judged against total_for_threshold (the full exam size),
    # NOT expected_question_count (this call's own batch size) -- see
    # original_total_items above. For a normal full-batch call the two are
    # equal anyway, so this changes nothing there.
    if len(generated_questions) != expected_question_count:
        missing = expected_question_count - len(generated_questions)
        missing_pct = (missing / total_for_threshold) * 100
        is_partial_retry = total_for_threshold != expected_question_count
        scope_note = (
            f" ({missing} of this call's {expected_question_count})" if is_partial_retry else ""
        )

        # Determine severity based on percentage of missing questions
        if missing_pct >= 10:  # 10% or more of the full exam missing = critical
            error_msg = (
                f"\n🔥 CRITICAL: Question count mismatch!\n"
                f"Expected: {expected_question_count} questions this call\n"
                f"Got: {len(generated_questions)} questions\n"
                f"Missing: {missing} questions ({missing_pct:.1f}% of the {total_for_threshold}-question exam)\n\n"
                f"Too many questions were lost during generation.\n"
                f"Try retrying the generation, or reducing the number of total items.\n"
            )
            logger.error(error_msg)
            # failed_slots carries the actual underlying error per failed slot (e.g. an
            # AIProviderError's message like "Could not reach Ollama. Start Ollama and
            # try again.") -- without this, the user only ever sees a count/percentage,
            # never WHY it failed.
            underlying = failed_slots[0][2] if failed_slots else None
            cause_note = f" Underlying error: {underlying}" if underlying else ""
            raise RuntimeError(
                f"❌ Generation incomplete: {missing} of {total_for_threshold} questions missing{scope_note} "
                f"({missing_pct:.1f}%). This is too significant to proceed. Try again.{cause_note}"
            )
        else:  # Less than 10% of the full exam missing = warning, allow to continue
            logger.warning(
                f"\n⚠️  PARTIAL GENERATION: {missing} of {total_for_threshold} questions missing{scope_note} "
                f"({missing_pct:.1f}%)\n"
                f"Generated {len(generated_questions)} questions successfully.\n"
                f"Continuing with partial TQS. You may want to regenerate the missing questions.\n"
            )
    else:
        logger.info(f"✓ Perfect generation: {expected_question_count} questions generated successfully")

    try:
        validate_tqs_before_stats(generated_questions)
    except ValueError as e:
        logger.error(f"Validation failed: {e}")
        raise RuntimeError(f"Generated questions invalid: {e}")

    # Calculate statistics
    total_points = sum(q.get("points", 0) for q in generated_questions)
    logger.info(f"\n{'='*60}")
    logger.info(f"TQS GENERATION COMPLETE")
    logger.info(f"{'='*60}")
    logger.info(f"Total questions: {len(generated_questions)}")
    logger.info(f"Total points: {total_points}")
    if failed_slots:
        logger.info(f"Failed slots: {len(failed_slots)} (recovered with partial TQS)")
    logger.info(f"{'='*60}\n")

    return generated_questions


def validate_question_fields(question: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Validate that a question has all required metadata fields.

    Do NOT rely on AI to provide structural metadata. All required fields
    must come from the assigned slot.

    Args:
        question: The question dictionary to validate

    Returns:
        Tuple of (is_valid, error_message)
    """
    required_fields = {
        "question_number": "Question number",
        "question_text": "Question text",
        "type": "Question type",
        "bloom": "Bloom level",
        "learning_outcome": "Learning outcome",
        "points": "Points value",
        "outcome_id": "Outcome ID"
    }

    missing_fields = []
    for field, display_name in required_fields.items():
        if field not in question:
            missing_fields.append(f"{display_name} ({field})")

    if missing_fields:
        return False, f"Missing required fields: {', '.join(missing_fields)}"

    # Validate field values
    if not question.get("question_text"):
        return False, "Question text is empty"

    if not question.get("type"):
        return False, "Question type is empty"

    if question.get("points", 0) <= 0:
        return False, f"Invalid points value: {question.get('points')}"

    return True, ""


def validate_tqs_before_stats(tqs: List[Dict[str, Any]]) -> bool:
    """
    Validate all questions have required fields before calculating statistics.

    Args:
        tqs: List of test questions

    Returns:
        True if all questions valid

    Raises:
        ValueError: If any question has missing fields
    """
    for idx, question in enumerate(tqs):
        is_valid, error_msg = validate_question_fields(question)
        if not is_valid:
            error_str = f"Question {idx + 1}: {error_msg}"
            logger.error(error_str)
            raise ValueError(error_str)

    logger.info(f"✓ All {len(tqs)} questions validated successfully")
    return True


def get_tqs_statistics(tqs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Generate statistics about the Test Question Sheet.

    Args:
        tqs: List of test questions

    Returns:
        Dictionary containing:
        - total_questions: Count of questions
        - total_points: Sum of all points
        - questions_by_type: Count per question type
        - points_by_type: Total points per type
        - questions_by_bloom: Count per Bloom level
        - points_by_bloom: Total points per Bloom level
    """

    stats = {
        "total_questions": len(tqs),
        "total_points": sum(q.get("points", 0) for q in tqs),
        "questions_by_type": {},
        "points_by_type": {},
        "questions_by_bloom": {},
        "points_by_bloom": {}
    }

    for question in tqs:
        qtype = question.get("type", "Unknown")
        bloom = question.get("bloom", "Unknown")
        points = question.get("points", 0)

        # By type
        stats["questions_by_type"][qtype] = stats["questions_by_type"].get(qtype, 0) + 1
        stats["points_by_type"][qtype] = stats["points_by_type"].get(qtype, 0) + points

        # By Bloom
        stats["questions_by_bloom"][bloom] = stats["questions_by_bloom"].get(bloom, 0) + 1
        stats["points_by_bloom"][bloom] = stats["points_by_bloom"].get(bloom, 0) + points

    return stats


def export_tqs_to_json(tqs: List[Dict[str, Any]], filename: str = "tqs_export.json") -> str:
    """
    Export TQS to JSON file.

    Args:
        tqs: List of test questions
        filename: Output filename

    Returns:
        Path to exported file
    """
    import json

    try:
        with open(filename, 'w') as f:
            json.dump(tqs, f, indent=2)
        logger.info(f"TQS exported to {filename}")
        return filename
    except Exception as e:
        logger.error(f"Failed to export TQS: {e}")
        return ""


def display_tqs_preview(tqs: List[Dict[str, Any]], max_questions: int = 3) -> None:
    """
    Display a preview of TQS questions (for debugging).

    Args:
        tqs: List of test questions
        max_questions: Maximum number to display
    """

    print("\n" + "="*80)
    print("TQS PREVIEW")
    print("="*80)

    for q in tqs[:max_questions]:
        print(f"\nQ{q.get('question_number', '?')}: {q.get('type', 'Unknown')} ({q.get('points', 0)} pts)")
        print(f"  Outcome: {q.get('outcome', '')[:60]}...")
        print(f"  Bloom: {q.get('bloom', 'Unknown')}")
        print(f"  Text: {q.get('question_text', '')[:80]}...")

        preview_canonical_type = normalize_question_type(q.get('type'))
        if preview_canonical_type == 'mcq':
            print(f"  Choices: {len(q.get('choices', []))} options")
            print(f"  Answer: {q.get('correct_answer', '?')}")

        elif preview_canonical_type in ('short_answer', 'identification'):
            key_preview = q.get('answer_key', '')[:50]
            print(f"  Key: {key_preview}...")

        else:
            sample_preview = q.get('sample_answer', '')[:50]
            print(f"  Sample: {sample_preview}...")
            if q.get('rubric'):
                criteria_count = len(q['rubric'].get('criteria', []))
                print(f"  Rubric: {criteria_count} criteria, {q['rubric'].get('total_points', 0)} pts")

    print("\n" + "="*80)
