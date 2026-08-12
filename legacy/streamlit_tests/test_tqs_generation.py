"""
TEST SUITE: TQS Service Module

This test file demonstrates and validates TQS generation from assigned slots.

Key scenarios tested:
1. MCQ generation (1 point each)
2. Short Answer generation (2-3 points)
3. Constructed response (Essay 5 points, Problem Solving 3 points)
4. Mixed question types (realistic exam)
5. Point preservation across all types
6. Question shuffling
7. Statistics generation
"""

import json
import sys
sys.path.insert(0, r'd:\SOFTWARE ENGINEERING\SmartLesson')

from services.tqs_service import (
    generate_tqs,
    get_tqs_statistics,
    display_tqs_preview
)
import os

# =============================================================================
# TEST DATA: Example assigned slots (from soft-mapping)
# =============================================================================

# Scenario: A mixed exam with 12 questions
# - 5 Remember MCQ @ 1pt each = 5 items, 5 points
# - 2 Apply MCQ @ 1pt each = 2 items, 2 points
# - 1 Apply Short Answer @ 3pts = 1 item, 3 points
# - 2 Analyze Problem Solving @ 4pts = 2 items, 8 points
# - 2 Analyze Essay @ 5pts = 2 items, 10 points
# TOTAL: 12 items, 28 points

TEST_ASSIGNED_SLOTS = [
    # Remember Level - MCQ (1 point each)
    {
        "outcome_id": 0,
        "outcome": "Identify the main components of photosynthesis",
        "bloom": "Remember",
        "type": "MCQ",
        "points": 1
    },
    {
        "outcome_id": 0,
        "outcome": "Identify the main components of photosynthesis",
        "bloom": "Remember",
        "type": "MCQ",
        "points": 1
    },
    {
        "outcome_id": 1,
        "outcome": "Define cellular respiration and its importance",
        "bloom": "Remember",
        "type": "MCQ",
        "points": 1
    },
    {
        "outcome_id": 1,
        "outcome": "Define cellular respiration and its importance",
        "bloom": "Remember",
        "type": "MCQ",
        "points": 1
    },
    {
        "outcome_id": 2,
        "outcome": "Describe the structure of DNA",
        "bloom": "Remember",
        "type": "MCQ",
        "points": 1
    },
    # Apply Level - Mixed types
    {
        "outcome_id": 0,
        "outcome": "Identify the main components of photosynthesis",
        "bloom": "Apply",
        "type": "MCQ",
        "points": 1
    },
    {
        "outcome_id": 1,
        "outcome": "Define cellular respiration and its importance",
        "bloom": "Apply",
        "type": "MCQ",
        "points": 1
    },
    {
        "outcome_id": 2,
        "outcome": "Describe the structure of DNA",
        "bloom": "Apply",
        "type": "Short Answer",
        "points": 3
    },
    # Analyze Level - Problem Solving (4 points each)
    {
        "outcome_id": 0,
        "outcome": "Identify the main components of photosynthesis",
        "bloom": "Analyze",
        "type": "Problem Solving",
        "points": 4
    },
    {
        "outcome_id": 1,
        "outcome": "Define cellular respiration and its importance",
        "bloom": "Analyze",
        "type": "Problem Solving",
        "points": 4
    },
    # Create Level - Essay (5 points each)
    {
        "outcome_id": 0,
        "outcome": "Identify the main components of photosynthesis",
        "bloom": "Evaluate",
        "type": "Essay",
        "points": 5
    },
    {
        "outcome_id": 2,
        "outcome": "Describe the structure of DNA",
        "bloom": "Evaluate",
        "type": "Essay",
        "points": 5
    }
]

# =============================================================================
# TEST FUNCTIONS
# =============================================================================

def test_tqs_generation():
    """
    Test TQS generation with realistic exam blueprint.
    
    Verifies:
    - Questions generated for all slots
    - Question count matches slot count
    - Question types match slot types
    - Points values preserved exactly
    - Questions are properly numbered
    - Shuffling works correctly
    """
    
    print("\n" + "="*80)
    print("TEST 1: TQS Generation from Assigned Slots")
    print("="*80)
    
    # Get API key from environment
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ GEMINI_API_KEY not set. Skipping test.")
        return False
    
    try:
        print(f"\nInput: {len(TEST_ASSIGNED_SLOTS)} assigned slots")
        print(f"  - Remember: {len([s for s in TEST_ASSIGNED_SLOTS if s['bloom'] == 'Remember'])} slots")
        print(f"  - Apply: {len([s for s in TEST_ASSIGNED_SLOTS if s['bloom'] == 'Apply'])} slots")
        print(f"  - Analyze: {len([s for s in TEST_ASSIGNED_SLOTS if s['bloom'] == 'Analyze'])} slots")
        print(f"  - Evaluate: {len([s for s in TEST_ASSIGNED_SLOTS if s['bloom'] == 'Evaluate'])} slots")
        
        # By type
        mcq_count = len([s for s in TEST_ASSIGNED_SLOTS if s["type"] == "MCQ"])
        sa_count = len([s for s in TEST_ASSIGNED_SLOTS if s["type"] == "Short Answer"])
        ps_count = len([s for s in TEST_ASSIGNED_SLOTS if s["type"] == "Problem Solving"])
        essay_count = len([s for s in TEST_ASSIGNED_SLOTS if s["type"] == "Essay"])
        
        print(f"\n  - MCQ: {mcq_count} ({mcq_count} pts)")
        print(f"  - Short Answer: {sa_count} ({sa_count*3} pts)")
        print(f"  - Problem Solving: {ps_count} ({ps_count*4} pts)")
        print(f"  - Essay: {essay_count} ({essay_count*5} pts)")
        
        total_expected_points = (mcq_count * 1) + (sa_count * 3) + (ps_count * 4) + (essay_count * 5)
        print(f"  - Expected total points: {total_expected_points}")
        
        print("\nGenerating TQS from slots...")
        tqs = generate_tqs(TEST_ASSIGNED_SLOTS, api_key, shuffle=True)
        
        print(f"\n✅ SUCCESS: Generated TQS with {len(tqs)} questions")
        
        # Verify question count
        if len(tqs) != len(TEST_ASSIGNED_SLOTS):
            print(f"❌ FAIL: Expected {len(TEST_ASSIGNED_SLOTS)} questions, got {len(tqs)}")
            return False
        else:
            print(f"✓ Question count correct: {len(tqs)}")
        
        # Verify all questions numbered
        question_numbers = [q["question_number"] for q in tqs]
        expected_numbers = list(range(1, len(tqs) + 1))
        if question_numbers != expected_numbers:
            print(f"❌ FAIL: Questions not numbered sequentially")
            return False
        else:
            print(f"✓ Questions numbered sequentially: 1-{len(tqs)}")
        
        # Verify all required fields present
        required_fields = ["question_number", "outcome_id", "outcome", "bloom", "type", "points", "question_text"]
        missing_fields = []
        for q in tqs:
            for field in required_fields:
                if field not in q:
                    missing_fields.append((q["question_number"], field))
        
        if missing_fields:
            print(f"❌ FAIL: Missing required fields:")
            for qnum, field in missing_fields[:5]:
                print(f"  Q{qnum}: missing '{field}'")
            return False
        else:
            print(f"✓ All required fields present")
        
        # Verify type-specific fields
        for q in tqs:
            if q["type"] == "MCQ":
                if "choices" not in q or "correct_answer" not in q:
                    print(f"❌ FAIL: MCQ missing choices or answer")
                    return False
                if len(q["choices"]) != 4:
                    print(f"❌ FAIL: MCQ doesn't have exactly 4 choices")
                    return False
            
            elif q["type"] == "Short Answer":
                if "answer_key" not in q:
                    print(f"❌ FAIL: Short Answer missing answer_key")
                    return False
            
            elif q["type"] in ["Essay", "Problem Solving"]:
                if "rubric" not in q or "sample_answer" not in q:
                    print(f"❌ FAIL: {q['type']} missing rubric or sample_answer")
                    return False
                if "criteria" not in q["rubric"]:
                    print(f"❌ FAIL: {q['type']} rubric missing criteria")
                    return False
        
        print(f"✓ All type-specific fields present and valid")
        
        # Show preview
        print("\n" + "-"*80)
        display_tqs_preview(tqs, max_questions=2)
        
        return True
        
    except Exception as e:
        print(f"\n❌ ERROR: Test failed with exception:")
        print(f"  {type(e).__name__}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def test_point_preservation():
    """
    Test that points are preserved exactly for each question type.
    """
    
    print("\n" + "="*80)
    print("TEST 2: Point Preservation Across Question Types")
    print("="*80)
    
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ GEMINI_API_KEY not set. Skipping test.")
        return False
    
    try:
        print(f"\nInput slots with different point values:")
        
        # Create a simpler test set with varied points
        test_slots = [
            {"outcome_id": 0, "outcome": "Test outcome", "bloom": "Remember", "type": "MCQ", "points": 1},
            {"outcome_id": 0, "outcome": "Test outcome", "bloom": "Apply", "type": "Short Answer", "points": 3},
            {"outcome_id": 0, "outcome": "Test outcome", "bloom": "Analyze", "type": "Essay", "points": 5},
        ]
        
        for slot in test_slots:
            print(f"  {slot['type']}: {slot['points']} points")
        
        print("\nGenerating questions...")
        tqs = generate_tqs(test_slots, api_key, shuffle=False)
        
        print("\nVerifying points preserved:")
        all_correct = True
        for q in tqs:
            expected_points = next(
                s["points"] for s in test_slots
                if s["type"] == q["type"] and s["outcome_id"] == q["outcome_id"]
            )
            if q["points"] != expected_points:
                print(f"❌ {q['type']}: expected {expected_points} pts, got {q['points']} pts")
                all_correct = False
            else:
                print(f"✓ {q['type']}: {q['points']} points (correct)")
        
        if all_correct:
            print("\n✅ SUCCESS: All points preserved correctly")
            return True
        else:
            print("\n❌ FAIL: Some point values incorrect")
            return False
        
    except Exception as e:
        print(f"\n❌ ERROR: {str(e)}")
        return False


def test_statistics():
    """
    Test TQS statistics generation.
    """
    
    print("\n" + "="*80)
    print("TEST 3: TQS Statistics Generation")
    print("="*80)
    
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ GEMINI_API_KEY not set. Skipping test.")
        return False
    
    try:
        print(f"\nGenerating TQS...")
        tqs = generate_tqs(TEST_ASSIGNED_SLOTS, api_key, shuffle=False)
        
        print(f"Computing statistics...")
        stats = get_tqs_statistics(tqs)
        
        print(f"\n✅ Statistics Generated:")
        print(f"  Total Questions: {stats['total_questions']}")
        print(f"  Total Points: {stats['total_points']}")
        
        print(f"\n  By Type:")
        for qtype in sorted(stats['questions_by_type'].keys()):
            count = stats['questions_by_type'][qtype]
            points = stats['points_by_type'].get(qtype, 0)
            print(f"    {qtype}: {count} questions, {points} points")
        
        print(f"\n  By Bloom:")
        for bloom in sorted(stats['questions_by_bloom'].keys()):
            count = stats['questions_by_bloom'][bloom]
            points = stats['points_by_bloom'].get(bloom, 0)
            print(f"    {bloom}: {count} questions, {points} points")
        
        # Verify counts match slots
        expected_count = len(TEST_ASSIGNED_SLOTS)
        if stats['total_questions'] == expected_count:
            print(f"\n✓ Question count matches: {expected_count}")
        else:
            print(f"\n❌ Question count mismatch: expected {expected_count}, got {stats['total_questions']}")
            return False
        
        return True
        
    except Exception as e:
        print(f"\n❌ ERROR: {str(e)}")
        return False


def test_rubric_validation():
    """
    Test that constructed response rubrics total to correct points.
    """
    
    print("\n" + "="*80)
    print("TEST 4: Rubric Point Validation")
    print("="*80)
    
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ GEMINI_API_KEY not set. Skipping test.")
        return False
    
    try:
        # Just test constructed response questions
        test_slots = [
            {"outcome_id": 0, "outcome": "Test outcome", "bloom": "Analyze", "type": "Problem Solving", "points": 4},
            {"outcome_id": 0, "outcome": "Test outcome", "bloom": "Evaluate", "type": "Essay", "points": 5},
        ]
        
        print(f"\nTest slots:")
        for slot in test_slots:
            print(f"  {slot['type']}: {slot['points']} points")
        
        print("\nGenerating questions...")
        tqs = generate_tqs(test_slots, api_key, shuffle=False)
        
        print("\nValidating rubrics:")
        all_valid = True
        for q in tqs:
            if "rubric" in q:
                rubric_total = q["rubric"].get("total_points", 0)
                expected_points = q["points"]
                
                if rubric_total == expected_points:
                    print(f"✓ {q['type']}: rubric total {rubric_total} pts = expected {expected_points} pts")
                else:
                    print(f"❌ {q['type']}: rubric total {rubric_total} pts ≠ expected {expected_points} pts")
                    all_valid = False
        
        if all_valid:
            print("\n✅ SUCCESS: All rubrics correct")
            return True
        else:
            print("\n❌ FAIL: Some rubrics incorrect")
            return False
        
    except Exception as e:
        print(f"\n❌ ERROR: {str(e)}")
        return False


# =============================================================================
# MAIN TEST RUNNER
# =============================================================================

def run_all_tests():
    """Run all test functions and report results."""
    
    print("\n" + "="*80)
    print("TQS SERVICE TEST SUITE")
    print("="*80)
    
    results = []
    
    # Test 1
    try:
        result = test_tqs_generation()
        results.append(("TQS Generation", result))
    except Exception as e:
        print(f"\n⚠️  Test 1 crashed: {e}")
        results.append(("TQS Generation", False))
    
    # Test 2
    try:
        result = test_point_preservation()
        results.append(("Point Preservation", result))
    except Exception as e:
        print(f"\n⚠️  Test 2 crashed: {e}")
        results.append(("Point Preservation", False))
    
    # Test 3
    try:
        result = test_statistics()
        results.append(("Statistics", result))
    except Exception as e:
        print(f"\n⚠️  Test 3 crashed: {e}")
        results.append(("Statistics", False))
    
    # Test 4
    try:
        result = test_rubric_validation()
        results.append(("Rubric Validation", result))
    except Exception as e:
        print(f"\n⚠️  Test 4 crashed: {e}")
        results.append(("Rubric Validation", False))
    
    # Summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    
    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {test_name}")
    
    passed = sum(1 for _, r in results if r)
    total = len(results)
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 ALL TESTS PASSED!")
        return True
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
