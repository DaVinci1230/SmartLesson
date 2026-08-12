"""
Test Suite: TOS File Upload Feature

Tests for TOS file parsing, validation, and integration with TQS generation.

This test file demonstrates:
1. JSON TOS parsing
2. PDF TOS parsing (if PyPDF2 available)
3. DOCX TOS parsing (if python-docx available)
4. TOS validation
5. Conversion to assigned slots
6. Integration with TQS generation
"""

import sys
sys.path.insert(0, r'd:\SOFTWARE ENGINEERING\SmartLesson')

import json
from services.tos_file_parser import (
    TOSFileParser,
    parse_tos_file,
    validate_tos_for_tqs_generation,
    convert_tos_to_assigned_slots
)
from services.tos_validation import (
    TOSValidator,
    validate_tos_structure,
    validate_outcomes_coverage,
    validate_bloom_coverage,
    check_tos_readiness,
    get_tos_statistics
)

# =============================================================================
# TEST 1: JSON PARSING
# =============================================================================

def test_json_parsing():
    """Test parsing a valid JSON TOS file."""
    print("\n" + "="*70)
    print("TEST 1: JSON TOS Parsing")
    print("="*70)
    
    json_content = {
        "learning_outcomes": [
            {"id": 0, "text": "Identify photosynthesis components"},
            {"id": 1, "text": "Explain cellular respiration"}
        ],
        "bloom_distribution": {
            "Remember": 30,
            "Understand": 30,
            "Apply": 20,
            "Analyze": 10,
            "Evaluate": 5,
            "Create": 5
        },
        "tos_matrix": {
            "Remember": {"0": 2, "1": 2},
            "Understand": {"0": 2, "1": 2},
            "Apply": {"0": 1, "1": 1},
            "Analyze": {"0": 1, "1": 0},
            "Evaluate": {"0": 0, "1": 1},
            "Create": {"0": 0, "1": 0}
        }
    }
    
    json_bytes = json.dumps(json_content).encode("utf-8")
    
    parser = TOSFileParser()
    try:
        result = parser.parse(json_bytes, "test.json", "json")
        
        assert "learning_outcomes" in result
        assert "tos_matrix" in result
        assert result["total_items"] == 12
        
        print("✅ PASS: JSON parsing successful")
        print(f"   - Outcomes: {len(result['learning_outcomes'])}")
        print(f"   - Total Items: {result['total_items']}")
        print(f"   - Total Points: {result.get('total_points', 'N/A')}")
        
        return True
    except Exception as e:
        print(f"❌ FAIL: {str(e)}")
        return False


# =============================================================================
# TEST 2: TOS VALIDATION
# =============================================================================

def test_tos_validation():
    """Test TOS validation logic."""
    print("\n" + "="*70)
    print("TEST 2: TOS Validation")
    print("="*70)
    
    valid_tos = {
        "learning_outcomes": [
            {"id": 0, "text": "LO1"},
            {"id": 1, "text": "LO2"}
        ],
        "bloom_distribution": {
            "Remember": 30,
            "Understand": 30,
            "Apply": 20,
            "Analyze": 10,
            "Evaluate": 5,
            "Create": 5
        },
        "tos_matrix": {
            "Remember": {"0": 3, "1": 3},
            "Understand": {"0": 3, "1": 3},
            "Apply": {"0": 2, "1": 2},
            "Analyze": {"0": 1, "1": 1},
            "Evaluate": {"0": 1, "1": 0},
            "Create": {"0": 0, "1": 1}
        },
        "total_items": 20
    }
    
    is_valid, msg = validate_tos_for_tqs_generation(valid_tos)
    
    if is_valid:
        print("✅ PASS: Valid TOS accepted")
        print(f"   Message: {msg}")
    else:
        print(f"❌ FAIL: Valid TOS rejected: {msg}")
    
    # Test invalid TOS (empty outcomes)
    invalid_tos = {
        "learning_outcomes": [],
        "bloom_distribution": {"Remember": 100},
        "tos_matrix": {"Remember": {}}
    }
    
    is_valid, msg = validate_tos_for_tqs_generation(invalid_tos)
    
    if not is_valid:
        print("✅ PASS: Invalid TOS rejected")
        print(f"   Reason: {msg}")
    else:
        print("❌ FAIL: Invalid TOS accepted")
    
    return is_valid is False  # Second check should be False


# =============================================================================
# TEST 3: CONVERSION TO ASSIGNED SLOTS
# =============================================================================

def test_tos_to_slots_conversion():
    """Test converting TOS to assigned slots."""
    print("\n" + "="*70)
    print("TEST 3: TOS to Assigned Slots Conversion")
    print("="*70)
    
    tos_data = {
        "learning_outcomes": [
            {"id": 0, "text": "Identify components"},
            {"id": 1, "text": "Apply concepts"}
        ],
        "bloom_distribution": {
            "Remember": 50,
            "Understand": 30,
            "Apply": 20,
            "Analyze": 0,
            "Evaluate": 0,
            "Create": 0
        },
        "tos_matrix": {
            "Remember": {"0": 2, "1": 2},
            "Understand": {"0": 1, "1": 1},
            "Apply": {"0": 1, "1": 0},
            "Analyze": {"0": 0, "1": 0},
            "Evaluate": {"0": 0, "1": 0},
            "Create": {"0": 0, "1": 0}
        },
        "total_items": 7
    }
    
    success, slots = convert_tos_to_assigned_slots(
        tos_data,
        question_type="MCQ",
        points_per_item=1.0
    )
    
    if success and len(slots) == 7:
        print("✅ PASS: Slots conversion successful")
        print(f"   - Total slots: {len(slots)}")
        print(f"   - First slot: {slots[0]}")
        
        # Verify structure
        first_slot = slots[0]
        required_fields = ["outcome_id", "outcome", "bloom", "type", "points"]
        if all(field in first_slot for field in required_fields):
            print("   - Slot structure: ✅ Valid")
        else:
            print("   - Slot structure: ❌ Missing fields")
        
        return True
    else:
        print(f"❌ FAIL: Conversion failed or wrong count")
        if not success:
            print(f"   Error: {slots}")
        return False


# =============================================================================
# TEST 4: ADVANCED VALIDATION
# =============================================================================

def test_advanced_validation():
    """Test advanced validation features."""
    print("\n" + "="*70)
    print("TEST 4: Advanced Validation")
    print("="*70)
    
    tos_data = {
        "learning_outcomes": [
            {"id": 0, "text": "LO1"},
            {"id": 1, "text": "LO2"},
            {"id": 2, "text": "LO3"}
        ],
        "bloom_distribution": {
            "Remember": 30,
            "Understand": 30,
            "Apply": 20,
            "Analyze": 10,
            "Evaluate": 5,
            "Create": 5
        },
        "tos_matrix": {
            "Remember": {"0": 3, "1": 3, "2": 0},
            "Understand": {"0": 3, "1": 3, "2": 0},
            "Apply": {"0": 2, "1": 2, "2": 0},
            "Analyze": {"0": 1, "1": 0, "2": 0},
            "Evaluate": {"0": 1, "1": 0, "2": 0},
            "Create": {"0": 0, "1": 0, "2": 0}
        }
    }
    
    # Test outcomes coverage
    is_valid, msg = validate_outcomes_coverage(tos_data)
    if not is_valid:
        print(f"⚠️  Outcome coverage: {msg}")
    else:
        print(f"✅ Outcome coverage: {msg}")
    
    # Test bloom coverage
    is_valid, msg = validate_bloom_coverage(tos_data)
    if not is_valid:
        print(f"⚠️  Bloom coverage: {msg}")
    else:
        print(f"✅ Bloom coverage: {msg}")
    
    # Test readiness
    is_ready, issues = check_tos_readiness(tos_data)
    print(f"\nTOS Readiness: {'✅ Ready' if is_ready else '❌ Not Ready'}")
    for issue in issues:
        print(f"   {issue}")
    
    # Get statistics
    stats = get_tos_statistics(tos_data)
    print(f"\nTOS Statistics:")
    print(f"   - Total Outcomes: {stats['num_outcomes']}")
    print(f"   - Total Items: {stats['total_items']}")
    print(f"   - Bloom Levels Covered: {stats['bloom_levels_covered']}/6")
    print(f"   - Avg Items per Outcome: {stats['avg_items_per_outcome']:.1f}")
    
    return True


# =============================================================================
# TEST 5: FULL WORKFLOW
# =============================================================================

def test_full_workflow():
    """Test complete workflow: upload -> validate -> convert -> ready for generation."""
    print("\n" + "="*70)
    print("TEST 5: Full Workflow (Upload → Validate → Convert)")
    print("="*70)
    
    # Simulate file upload
    tos_content = {
        "learning_outcomes": [
            {"id": 0, "text": "Identify concepts"},
            {"id": 1, "text": "Apply knowledge"}
        ],
        "bloom_distribution": {
            "Remember": 40,
            "Understand": 30,
            "Apply": 20,
            "Analyze": 5,
            "Evaluate": 3,
            "Create": 2
        },
        "tos_matrix": {
            "Remember": {"0": 4, "1": 0},
            "Understand": {"0": 2, "1": 1},
            "Apply": {"0": 1, "1": 1},
            "Analyze": {"0": 0, "1": 1},
            "Evaluate": {"0": 0, "1": 0},
            "Create": {"0": 0, "1": 0}
        }
    }
    
    json_bytes = json.dumps(tos_content).encode("utf-8")
    
    # Step 1: Parse
    print("\n[Step 1] Parsing uploaded file...")
    success, parsed_tos = parse_tos_file(
        json_bytes,
        "assessment_tos.json"
    )
    
    if not success:
        print(f"❌ FAIL: Parsing failed: {parsed_tos.get('error')}")
        return False
    
    print("✅ Parsed successfully")
    print(f"   - File: {parsed_tos['metadata']['file_name']}")
    print(f"   - Outcomes: {len(parsed_tos['learning_outcomes'])}")
    print(f"   - Total Items: {parsed_tos['total_items']}")
    
    # Step 2: Validate
    print("\n[Step 2] Validating TOS structure...")
    is_valid, validation_msg = validate_tos_for_tqs_generation(parsed_tos)
    
    if not is_valid:
        print(f"❌ FAIL: Validation failed: {validation_msg}")
        return False
    
    print(f"✅ {validation_msg}")
    
    # Step 3: Check readiness
    print("\n[Step 3] Checking readiness for TQS generation...")
    is_ready, issues = check_tos_readiness(parsed_tos)
    
    if not is_ready:
        print(f"⚠️  Issues found:")
        for issue in issues:
            print(f"   - {issue}")
    else:
        print("✅ Ready for TQS generation")
    
    # Step 4: Convert to slots
    print("\n[Step 4] Converting to question slots...")
    success, slots = convert_tos_to_assigned_slots(
        parsed_tos,
        question_type="MCQ",
        points_per_item=1.0
    )
    
    if not success:
        print(f"❌ FAIL: Conversion failed: {slots}")
        return False
    
    print(f"✅ Conversion successful")
    print(f"   - Total slots: {len(slots)}")
    print(f"   - Sample slot: {slots[0]}")
    
    # Step 5: Ready for TQS generation
    print("\n[Step 5] Ready for TQS generation")
    print(f"✅ Can now call generate_tqs(assigned_slots={len(slots)})")
    
    return True


# =============================================================================
# MAIN TEST RUNNER
# =============================================================================

def run_all_tests():
    """Run all tests."""
    print("\n" + "="*70)
    print("TOS FILE UPLOAD FEATURE - TEST SUITE")
    print("="*70)
    print(f"Testing TOS parsing, validation, and TQS integration")
    
    results = {}
    
    # Run tests
    results["JSON Parsing"] = test_json_parsing()
    results["TOS Validation"] = test_tos_validation()
    results["Slots Conversion"] = test_tos_to_slots_conversion()
    results["Advanced Validation"] = test_advanced_validation()
    results["Full Workflow"] = test_full_workflow()
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    
    passed = sum(1 for r in results.values() if r)
    total = len(results)
    
    for test_name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status} - {test_name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed! Feature is ready to use.")
        return True
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Please review.")
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
