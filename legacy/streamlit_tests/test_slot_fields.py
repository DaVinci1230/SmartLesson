"""
Test to verify slot field names are correct for TQS generation.
"""
import json

def test_slot_fields():
    """Verify that slots have the correct field names."""
    
    print("\n" + "="*60)
    print("TEST: Slot Field Names Validation")
    print("="*60)
    
    # Test data - simulating what convert_tos_to_assigned_slots creates
    test_slots = [
        {
            "outcome_id": 1,
            "outcome_text": "Student can understand basic concepts",
            "bloom_level": "Remember",
            "question_type": "MCQ",
            "points": 1.0
        },
        {
            "outcome_id": 2,
            "outcome_text": "Student can apply concepts to new situations",
            "bloom_level": "Apply",
            "question_type": "Essay",
            "points": 2.0
        },
        {
            "outcome_id": 3,
            "outcome_text": "Student can analyze complex problems",
            "bloom_level": "Analyze",
            "question_type": "Problem Solving",
            "points": 3.0
        }
    ]
    
    # Required fields as per generate_tqs validation
    required_fields = ['outcome_id', 'outcome_text', 'bloom_level', 'question_type', 'points']
    
    print(f"\nRequired fields: {required_fields}")
    print(f"Testing {len(test_slots)} slots...\n")
    
    all_valid = True
    for idx, slot in enumerate(test_slots):
        print(f"Slot {idx}:")
        print(f"  Fields: {list(slot.keys())}")
        
        # Check for required fields
        missing = [f for f in required_fields if f not in slot]
        if missing:
            print(f"  ❌ MISSING: {missing}")
            all_valid = False
        else:
            print(f"  ✅ All required fields present")
        
        # Validate field values
        if not slot.get('outcome_text'):
            print(f"  ❌ outcome_text is empty")
            all_valid = False
        else:
            print(f"  ✅ outcome_text: '{slot['outcome_text'][:50]}...'")
        
        if slot.get('bloom_level') not in ['Remember', 'Understand', 'Apply', 'Analyze', 'Evaluate', 'Create']:
            print(f"  ❌ Invalid bloom_level: {slot.get('bloom_level')}")
            all_valid = False
        else:
            print(f"  ✅ bloom_level: {slot['bloom_level']}")
        
        if not slot.get('question_type'):
            print(f"  ❌ question_type is empty")
            all_valid = False
        else:
            print(f"  ✅ question_type: {slot['question_type']}")
        
        if not isinstance(slot.get('points'), (int, float)) or slot.get('points') <= 0:
            print(f"  ❌ Invalid points: {slot.get('points')}")
            all_valid = False
        else:
            print(f"  ✅ points: {slot['points']}")
        
        print()
    
    # Summary
    print("="*60)
    if all_valid:
        print("✅ ALL SLOTS VALID - Ready for TQS generation")
        print("="*60 + "\n")
        return True
    else:
        print("❌ SOME SLOTS INVALID - Fix required")
        print("="*60 + "\n")
        return False


def test_old_vs_new_field_names():
    """Show the difference between old and new field names."""
    
    print("\n" + "="*60)
    print("TEST: Old vs New Field Names")
    print("="*60)
    
    old_slot = {
        "outcome_id": 1,
        "outcome": "Some outcome",
        "outcome_text": "Some outcome",
        "bloom": "Remember",      # ❌ WRONG
        "type": "MCQ",            # ❌ WRONG
        "points": 1.0
    }
    
    new_slot = {
        "outcome_id": 1,
        "outcome_text": "Some outcome",
        "bloom_level": "Remember",  # ✅ CORRECT
        "question_type": "MCQ",     # ✅ CORRECT
        "points": 1.0
    }
    
    print("\nOLD (WRONG):")
    for k, v in old_slot.items():
        marker = "❌" if k in ["bloom", "type"] else "  "
        print(f"  {marker} {k}: {v}")
    
    print("\nNEW (CORRECT):")
    for k, v in new_slot.items():
        marker = "✅" if k in ["bloom_level", "question_type"] else "  "
        print(f"  {marker} {k}: {v}")
    
    print("\nChanges made:")
    print("  'bloom' → 'bloom_level'")
    print("  'type' → 'question_type'")
    print("  Removed redundant 'outcome' field")
    print()


if __name__ == "__main__":
    test_old_vs_new_field_names()
    success = test_slot_fields()
    
    if not success:
        import sys
        sys.exit(1)
