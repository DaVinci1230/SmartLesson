"""
Test script for Question Update API

This script tests the validated update endpoint with various scenarios.

Usage:
    1. Start the API server: uvicorn api_server:app --reload
    2. Run this script: python test_update_api.py
"""

import requests
import json
from typing import Dict, Any

BASE_URL = "http://localhost:8000/api"


def print_result(test_name: str, result: Dict[str, Any]):
    """Pretty print test results."""
    print(f"\n{'='*60}")
    print(f"Test: {test_name}")
    print(f"{'='*60}")
    
    if result.get('success'):
        print(f"✅ SUCCESS: {result.get('message')}")
        if result.get('data'):
            print(f"\nUpdated Question:")
            print(f"  Number: {result['data'].get('question_number')}")
            print(f"  Text: {result['data'].get('question_text')[:60]}...")
            print(f"  Bloom: {result['data'].get('bloom_level')}")
            print(f"  Points: {result['data'].get('points')}")
            if result['data'].get('choices'):
                print(f"  Choices: {result['data'].get('choices')}")
                print(f"  Answer: {result['data'].get('correct_answer')}")
    else:
        print(f"❌ FAILED: {result.get('message')}")
        if result.get('errors'):
            print(f"\nErrors:")
            for error in result['errors']:
                print(f"  - {error}")


def update_question(index: int, data: Dict[str, Any]) -> Dict[str, Any]:
    """Send update request to API."""
    try:
        response = requests.put(
            f"{BASE_URL}/questions/{index}",
            json=data,
            timeout=10
        )
        return response.json()
    except requests.exceptions.ConnectionError:
        return {
            'success': False,
            'message': 'Cannot connect to API server. Is it running?',
            'errors': ['Connection refused - Start server with: uvicorn api_server:app --reload']
        }
    except Exception as e:
        return {
            'success': False,
            'message': f'Request failed: {str(e)}',
            'errors': [str(e)]
        }


def main():
    """Run all tests."""
    print("\n" + "="*60)
    print("🧪 Testing Question Update API")
    print("="*60)
    
    # Check if server is running
    try:
        response = requests.get(f"http://localhost:8000/health", timeout=2)
        if response.status_code == 200:
            print("✅ API server is running")
        else:
            print("⚠️  API server responded but may have issues")
    except:
        print("❌ API server is not running!")
        print("   Start it with: uvicorn api_server:app --reload")
        return
    
    # ========================================
    # Test 1: Full MCQ Update
    # ========================================
    test1_data = {
        "question_text": "What is the capital of France?",
        "choices": ["London", "Paris", "Berlin", "Madrid"],
        "correct_answer": "B",
        "bloom_level": "Remember",
        "points": 2.0
    }
    result1 = update_question(0, test1_data)
    print_result("Full MCQ Update", result1)
    
    # ========================================
    # Test 2: Partial Update (Points Only)
    # ========================================
    test2_data = {
        "points": 3.0
    }
    result2 = update_question(0, test2_data)
    print_result("Partial Update - Points Only", result2)
    
    # ========================================
    # Test 3: Update Bloom Level Only
    # ========================================
    test3_data = {
        "bloom_level": "Apply"
    }
    result3 = update_question(0, test3_data)
    print_result("Partial Update - Bloom Level Only", result3)
    
    # ========================================
    # Test 4: Update Choices and Answer
    # ========================================
    test4_data = {
        "choices": ["Rome", "Paris", "Athens", "Vienna"],
        "correct_answer": "B"
    }
    result4 = update_question(0, test4_data)
    print_result("Update Choices and Correct Answer", result4)
    
    # ========================================
    # Test 5: Validation Error - Invalid Answer
    # ========================================
    test5_data = {
        "correct_answer": "E"  # Invalid - must be A, B, C, or D
    }
    result5 = update_question(0, test5_data)
    print_result("Validation Error - Invalid Correct Answer", result5)
    
    # ========================================
    # Test 6: Validation Error - Invalid Points
    # ========================================
    test6_data = {
        "points": -5  # Invalid - must be > 0
    }
    result6 = update_question(0, test6_data)
    print_result("Validation Error - Negative Points", result6)
    
    # ========================================
    # Test 7: Validation Error - Wrong Number of Choices
    # ========================================
    test7_data = {
        "choices": ["A", "B", "C"]  # Invalid - must have exactly 4
    }
    result7 = update_question(0, test7_data)
    print_result("Validation Error - Wrong Number of Choices", result7)
    
    # ========================================
    # Test 8: Validation Error - Invalid Bloom Level
    # ========================================
    test8_data = {
        "bloom_level": "SuperAdvanced"  # Invalid
    }
    result8 = update_question(0, test8_data)
    print_result("Validation Error - Invalid Bloom Level", result8)
    
    # ========================================
    # Test 9: Multiple Field Update
    # ========================================
    test9_data = {
        "question_text": "Which city is the capital of Germany?",
        "bloom_level": "Understand",
        "points": 2.5
    }
    result9 = update_question(0, test9_data)
    print_result("Multiple Field Update", result9)
    
    # ========================================
    # Summary
    # ========================================
    print("\n" + "="*60)
    print("📊 Test Summary")
    print("="*60)
    
    results = [result1, result2, result3, result4, result5, result6, result7, result8, result9]
    success_count = sum(1 for r in results if r.get('success'))
    total_count = len(results)
    
    print(f"Total Tests: {total_count}")
    print(f"Successful: {success_count}")
    print(f"Failed: {total_count - success_count}")
    
    # Expected results
    expected_success = [True, True, True, True, False, False, False, False, True]
    actual_success = [r.get('success') for r in results]
    
    if expected_success == actual_success:
        print("\n✅ All tests behaved as expected!")
    else:
        print("\n⚠️  Some tests didn't behave as expected")
        print("Expected:", expected_success)
        print("Actual:  ", actual_success)
    
    print("\n" + "="*60)


if __name__ == "__main__":
    main()
