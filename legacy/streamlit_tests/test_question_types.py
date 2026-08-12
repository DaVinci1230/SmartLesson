"""
Question Type Distribution - Verification Test Script

This script tests all functionality of the question type distribution
feature to ensure everything is working correctly.

Run this to verify the implementation before deploying.
"""

from services.question_type_service import (
    QuestionType,
    validate_question_type_distribution,
    compute_total_points,
    get_default_question_types,
    format_question_types_for_display,
    create_question_type
)


def test_1_create_question_type():
    """Test 1: Create QuestionType objects"""
    print("\n" + "="*60)
    print("TEST 1: Create QuestionType Objects")
    print("="*60)
    
    # Create using dataclass
    qt1 = QuestionType("MCQ", 40, 1)
    assert qt1.type == "MCQ"
    assert qt1.items == 40
    assert qt1.points_per_item == 1
    assert qt1.total_points() == 40.0
    print("✅ QuestionType creation works")
    
    # Create using factory
    qt2 = create_question_type("Essay", 5, 10)
    assert qt2.type == "Essay"
    assert qt2.total_points() == 50.0
    print("✅ Factory function works")
    
    # Test to_dict
    qt_dict = qt1.to_dict()
    assert qt_dict == {"type": "MCQ", "items": 40, "points_per_item": 1}
    print("✅ Serialization works")
    
    # Test from_dict
    qt3 = QuestionType.from_dict(qt_dict)
    assert qt3 == qt1
    print("✅ Deserialization works")


def test_2_default_question_types():
    """Test 2: Get default question types"""
    print("\n" + "="*60)
    print("TEST 2: Default Question Types")
    print("="*60)
    
    defaults = get_default_question_types()
    assert len(defaults) == 6
    print(f"✅ Loaded {len(defaults)} default types")
    
    for qt in defaults:
        assert isinstance(qt, QuestionType)
        assert qt.items == 0  # All have 0 items initially
        print(f"  - {qt.type}: {qt.points_per_item} pts each")


def test_3_compute_total_points():
    """Test 3: Compute total points"""
    print("\n" + "="*60)
    print("TEST 3: Compute Total Points")
    print("="*60)
    
    # Scenario 1: Basic computation
    types = [
        QuestionType("MCQ", 40, 1),
        QuestionType("Essay", 10, 2),
        QuestionType("Problem Solving", 10, 3)
    ]
    
    total = compute_total_points(types)
    expected = (40*1) + (10*2) + (10*3)
    assert total == expected
    print(f"✅ Computed total: {total} (expected: {expected})")
    
    # Scenario 2: Empty list
    total_empty = compute_total_points([])
    assert total_empty == 0.0
    print("✅ Empty list returns 0.0")
    
    # Scenario 3: Single type
    total_single = compute_total_points([QuestionType("MCQ", 50, 2)])
    assert total_single == 100.0
    print("✅ Single type: 50 items × 2 pts = 100.0")


def test_4_validation():
    """Test 4: Validation logic"""
    print("\n" + "="*60)
    print("TEST 4: Validation Logic")
    print("="*60)
    
    # Test 4A: Valid distribution
    types_valid = [
        QuestionType("MCQ", 40, 1),
        QuestionType("Essay", 20, 1)
    ]
    is_valid, errors = validate_question_type_distribution(types_valid, 60)
    assert is_valid == True
    assert len(errors) == 0
    print("✅ Valid distribution passes")
    
    # Test 4B: Item count mismatch
    types_mismatch = [
        QuestionType("MCQ", 40, 1),
        QuestionType("Essay", 15, 1)
    ]
    is_valid, errors = validate_question_type_distribution(types_mismatch, 60)
    assert is_valid == False
    assert any("must equal" in e for e in errors)
    print("✅ Item mismatch detected")
    
    # Test 4C: Zero items
    types_zero = [
        QuestionType("MCQ", 0, 1)
    ]
    is_valid, errors = validate_question_type_distribution(types_zero, 0)
    assert is_valid == False
    assert any("at least 1 item" in e for e in errors)
    print("✅ Zero items detected")
    
    # Test 4D: Zero points
    types_zero_pts = [
        QuestionType("MCQ", 10, 0)
    ]
    is_valid, errors = validate_question_type_distribution(types_zero_pts, 10)
    assert is_valid == False
    assert any("positive points" in e for e in errors)
    print("✅ Zero points detected")
    
    # Test 4E: Duplicate types
    types_dup = [
        QuestionType("MCQ", 30, 1),
        QuestionType("MCQ", 30, 1)
    ]
    is_valid, errors = validate_question_type_distribution(types_dup, 60)
    assert is_valid == False
    assert len(errors) > 0  # Should have at least one error
    print("✅ Duplicate types detected")
    
    # Test 4F: Empty list
    is_valid, errors = validate_question_type_distribution([], 0)
    assert is_valid == False
    assert len(errors) > 0
    print("✅ Empty list detected")


def test_5_format_for_display():
    """Test 5: Display formatting"""
    print("\n" + "="*60)
    print("TEST 5: Display Formatting")
    print("="*60)
    
    types = [
        QuestionType("MCQ", 40, 1),
        QuestionType("Essay", 10, 5)
    ]
    
    display = format_question_types_for_display(types)
    
    # Check structure
    assert len(display) == 3  # 2 types + 1 total row
    print(f"✅ Formatted {len(display)} rows (2 types + 1 total)")
    
    # Check total row
    total_row = display[-1]
    assert total_row["Question Type"] == "TOTAL"
    assert total_row["No. of Items"] == 50
    assert total_row["Total Points"] == 90  # (40*1) + (10*5)
    print(f"✅ Total row: {total_row['No. of Items']} items, {total_row['Total Points']} points")
    
    # Check individual rows
    for i, row in enumerate(display[:-1]):
        assert "Question Type" in row
        assert "No. of Items" in row
        assert "Points Per Item" in row
        assert "Total Points" in row
    print("✅ All display columns present")


def test_6_integrated_workflow():
    """Test 6: Complete workflow"""
    print("\n" + "="*60)
    print("TEST 6: Integrated Workflow")
    print("="*60)
    
    print("\n1. Teacher defines question types:")
    types = [
        QuestionType("Multiple Choice", 40, 1),
        QuestionType("Short Answer", 10, 2),
        QuestionType("Essay", 5, 4),
        QuestionType("Problem Solving", 5, 3)
    ]
    
    for qt in types:
        print(f"   - {qt.type}: {qt.items} items × {qt.points_per_item} pts = {qt.total_points()}")
    
    print("\n2. System validates:")
    total_items = sum(qt.items for qt in types)
    is_valid, errors = validate_question_type_distribution(types, total_items)
    
    if is_valid:
        print(f"   ✅ {total_items} total items")
    else:
        print(f"   ❌ Validation failed: {errors}")
    
    print("\n3. System computes totals:")
    total_pts = compute_total_points(types)
    print(f"   Total Points = {total_pts}")
    print(f"   Breakdown: (40×1) + (10×2) + (5×4) + (5×3) = 40 + 20 + 20 + 15 = 95")
    
    print("\n4. System generates TOS with:")
    print(f"   - Total Items: {total_items}")
    print(f"   - Total Points: {total_pts}")
    print(f"   - Question Types: {len(types)}")
    
    assert is_valid
    assert total_pts == 95.0
    assert total_items == 60
    print("\n✅ Integrated workflow complete")


def test_7_error_handling():
    """Test 7: Error handling and edge cases"""
    print("\n" + "="*60)
    print("TEST 7: Error Handling")
    print("="*60)
    
    # Test factory with invalid input
    try:
        create_question_type("", 10, 1)  # Empty name
        assert False, "Should raise error"
    except ValueError as e:
        print(f"✅ Caught empty name error: {e}")
    
    try:
        create_question_type("MCQ", -5, 1)  # Negative items
        assert False, "Should raise error"
    except ValueError as e:
        print(f"✅ Caught negative items error: {e}")
    
    try:
        create_question_type("MCQ", 10, 0)  # Zero points
        assert False, "Should raise error"
    except ValueError as e:
        print(f"✅ Caught zero points error: {e}")
    
    # Test decimal points per item
    qt_decimal = QuestionType("Weighted Item", 20, 1.5)
    assert qt_decimal.total_points() == 30.0
    print("✅ Decimal points per item: 20 × 1.5 = 30.0")


def run_all_tests():
    """Run all tests"""
    print("\n" + "="*70)
    print("QUESTION TYPE DISTRIBUTION - VERIFICATION TEST SUITE")
    print("="*70)
    
    try:
        test_1_create_question_type()
        test_2_default_question_types()
        test_3_compute_total_points()
        test_4_validation()
        test_5_format_for_display()
        test_6_integrated_workflow()
        test_7_error_handling()
        
        print("\n" + "="*70)
        print("✅ ALL TESTS PASSED!")
        print("="*70)
        print("\nThe Question Type Distribution feature is working correctly.")
        print("Ready for deployment and use in Streamlit app.")
        print("="*70 + "\n")
        
        return True
    
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        return False
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = run_all_tests()
    exit(0 if success else 1)
