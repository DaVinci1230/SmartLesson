#!/usr/bin/env python3
"""
GEMINI AI SERVICE - TEST SCRIPT

Run this script to verify that your Gemini integration is working correctly.

Usage:
    python test_ai_service.py

Requirements:
    - GEMINI_API_KEY set in .env file
    - google-generativeai>=0.3.2 installed
    - jsonschema>=4.26.0 installed
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.ai_service import (
    classify_competencies_bloom,
    generate_test_questions,
    batch_classify_and_generate
)
from core.config import GEMINI_API_KEY


def test_imports():
    """Test that all imports work correctly."""
    print("=" * 70)
    print("TEST 1: Verifying Imports and Configuration")
    print("=" * 70)
    
    try:
        print("[PASS] Successfully imported ai_service functions")
        print("[PASS] Successfully imported GEMINI_API_KEY from config")
        
        if GEMINI_API_KEY:
            print("[PASS] GEMINI_API_KEY is set (length: {})".format(len(GEMINI_API_KEY)))
        else:
            print("[FAIL] GEMINI_API_KEY is not set!")
            return False
        
        return True
    except ImportError as e:
        print(f"[FAIL] Import Error: {e}")
        return False


def test_bloom_classification():
    """Test Bloom classification with a simple competency."""
    print("\n" + "=" * 70)
    print("TEST 2: Bloom Classification")
    print("=" * 70)
    
    test_competencies = [
        "Identify the parts of a plant cell",
        "Explain how photosynthesis works",
        "Design an experiment to test plant growth",
    ]
    
    print(f"Testing with {len(test_competencies)} competencies:")
    for i, c in enumerate(test_competencies, 1):
        print(f"  {i}. {c}")
    
    try:
        print("\n[RUN] Calling Gemini API...")
        result = classify_competencies_bloom(
            competencies=test_competencies,
            api_key=GEMINI_API_KEY
        )
        
        print("[PASS] Classification successful!")
        print("\nResults:")
        for item in result["competencies"]:
            print(f"\n  Competency: {item['text']}")
            print(f"  Bloom Level: {item['bloom_level']}")
            print(f"  Justification: {item['justification']}")
        
        return True
        
    except Exception as e:
        print(f"[FAIL] Error: {type(e).__name__}: {str(e)}")
        print("\nTroubleshooting:")
        print("  1. Check GEMINI_API_KEY is valid")
        print("  2. Check internet connection")
        print("  3. Check google-generativeai is installed")
        return False


def test_question_generation():
    """Test question generation with a simple competency."""
    print("\n" + "=" * 70)
    print("TEST 3: Test Question Generation")
    print("=" * 70)
    
    test_data = {
        "competency": "Explain the water cycle",
        "bloom_level": "Understand",
        "num_items": 3,
        "subject": "Science",
        "context": "Grade 8"
    }
    
    print(f"Test Parameters:")
    print(f"  Competency: {test_data['competency']}")
    print(f"  Bloom Level: {test_data['bloom_level']}")
    print(f"  Number of Questions: {test_data['num_items']}")
    print(f"  Subject: {test_data['subject']}")
    print(f"  Context: {test_data['context']}")
    
    try:
        print("\n[RUN] Calling Gemini API...")
        result = generate_test_questions(
            competency=test_data["competency"],
            bloom_level=test_data["bloom_level"],
            num_items=test_data["num_items"],
            api_key=GEMINI_API_KEY,
            subject=test_data["subject"],
            context=test_data["context"]
        )
        
        print(f"[PASS] Generated {len(result['questions'])} questions!")
        print("\nQuestion Samples:")
        
        for i, q in enumerate(result["questions"][:2], 1):  # Show first 2
            print(f"\n  Question {i}:")
            print(f"    Type: {q['type']}")
            print(f"    Question: {q['question']}")
            print(f"    Difficulty: {q['difficulty']}")
            print(f"    Choices: {q['choices']}")
            print(f"    Answer: {q['answer']}")
        
        if len(result["questions"]) > 2:
            print(f"\n  ... and {len(result['questions']) - 2} more questions")
        
        return True
        
    except Exception as e:
        print(f"[FAIL] Error: {type(e).__name__}: {str(e)}")
        return False


def test_batch_processing():
    """Test batch classification and generation."""
    print("\n" + "=" * 70)
    print("TEST 4: Batch Processing (Classify + Generate)")
    print("=" * 70)
    
    test_data = {
        "competencies": [
            "Define key biology terms",
            "Analyze enzyme function",
        ],
        "bloom_weights": {
            "Remember": 20,
            "Understand": 25,
            "Apply": 20,
            "Analyze": 20,
            "Evaluate": 10,
            "Create": 5
        },
        "total_items": 10,  # Small number for testing
        "subject": "Biology",
        "context": "High School"
    }
    
    print(f"Test Parameters:")
    print(f"  Competencies: {len(test_data['competencies'])}")
    print(f"  Total Items: {test_data['total_items']}")
    print(f"  Bloom Distribution: {test_data['bloom_weights']}")
    
    try:
        print("\n[RUN] Calling Gemini API for batch processing...")
        result = batch_classify_and_generate(
            competencies=test_data["competencies"],
            bloom_weights=test_data["bloom_weights"],
            total_items=test_data["total_items"],
            api_key=GEMINI_API_KEY,
            subject=test_data["subject"],
            context=test_data["context"]
        )
        
        print(f"[PASS] Batch processing successful!")
        print(f"\nResults Summary:")
        print(f"  Classifications: {len(result['classifications']['competencies'])}")
        print(f"  Total Questions Generated: {result['total_questions']}")
        
        print(f"\nQuestions per competency:")
        for comp, questions in result["questions_by_competency"].items():
            print(f"  - {comp[:40]}...: {len(questions)} questions")
        
        return True
        
    except Exception as e:
        print(f"[FAIL] Error: {type(e).__name__}: {str(e)}")
        return False


def test_json_validation():
    """Test JSON validation with intentionally bad data."""
    print("\n" + "=" * 70)
    print("TEST 5: JSON Validation (Error Handling)")
    print("=" * 70)
    
    print("Testing validation with invalid JSON structure...")
    
    try:
        from services.ai_service import validate_json_response, BLOOM_CLASSIFICATION_SCHEMA
        
        # Invalid data (missing required field)
        invalid_data = {
            "competencies": [
                {
                    "text": "Missing bloom_level",
                    "justification": "This should fail"
                }
            ]
        }
        
        print("Attempting to validate invalid JSON...")
        validate_json_response(invalid_data, BLOOM_CLASSIFICATION_SCHEMA)
        print("[FAIL] Validation should have failed!")
        return False
        
    except Exception as e:
        print(f"[PASS] Validation correctly rejected invalid JSON: {type(e).__name__}")
        return True


def print_summary(results):
    """Print test summary."""
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)
    
    test_names = [
        "Imports & Configuration",
        "Bloom Classification",
        "Question Generation",
        "Batch Processing",
        "JSON Validation"
    ]
    
    passed = sum(results.values())
    total = len(results)
    
    for name, passed_test in zip(test_names, results.values()):
        status = "[PASS]" if passed_test else "[FAIL]"
        print(f"{status}: {name}")
    
    print("=" * 70)
    print(f"Result: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All tests passed! Gemini integration is working correctly.")
    else:
        print(f"⚠️  {total - passed} test(s) failed. See details above.")
    
    return passed == total


def main():
    """Run all tests."""
    print("\n" + "=" * 70)
    print("SMARTLESSON - GEMINI AI SERVICE TEST SUITE")
    print("=" * 70)
    
    results = {}
    
    # Test 1: Imports
    results["imports"] = test_imports()
    if not results["imports"]:
        print("\n[FAIL] Cannot proceed without proper configuration.")
        return False
    
    # Test 2: Bloom Classification
    results["bloom"] = test_bloom_classification()
    
    # Test 3: Question Generation
    results["questions"] = test_question_generation()
    
    # Test 4: Batch Processing
    results["batch"] = test_batch_processing()
    
    # Test 5: JSON Validation
    results["validation"] = test_json_validation()
    
    # Print summary
    all_passed = print_summary(results)
    
    return all_passed


if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n⚠️  Tests interrupted by user.")
        sys.exit(2)
    except Exception as e:
        print(f"\n[FAIL] Unexpected error: {type(e).__name__}: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
