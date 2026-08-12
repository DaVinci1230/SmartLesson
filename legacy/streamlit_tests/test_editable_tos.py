"""
Test suite for editable TOS functionality in Generate TQS tab.

Tests:
1. delete_outcome_from_tos() - removing outcome and updating matrix
2. calculate_mixed_distribution_slots() - mixed type distribution
"""

import sys
import json
import random

# Mock Streamlit for testing
class MockSession:
    def __init__(self):
        self.data = {}
    
    def __contains__(self, key):
        return key in self.data
    
    def __setitem__(self, key, value):
        self.data[key] = value
    
    def __getitem__(self, key):
        return self.data[key]
    
    def get(self, key, default=None):
        return self.data.get(key, default)

# Sample TOS data for testing
SAMPLE_TOS = {
    "learning_outcomes": [
        {"id": 1, "text": "Outcome 1: Fundamental concepts", "hours": 2},
        {"id": 2, "text": "Outcome 2: Advanced applications", "hours": 3},
        {"id": 3, "text": "Outcome 3: Integration and synthesis", "hours": 1}
    ],
    "tos_matrix": {
        "Remember": {1: 2, 2: 1, 3: 0},
        "Understand": {1: 2, 2: 2, 3: 1},
        "Apply": {1: 1, 2: 3, 3: 1},
        "Analyze": {1: 0, 2: 2, 3: 2},
        "Evaluate": {1: 0, 2: 1, 3: 2},
        "Create": {1: 0, 2: 0, 3: 1}
    },
    "total_items": 20
}

def delete_outcome_from_tos(tos_data, outcome_id):
    """Remove an outcome from TOS and update the matrix."""
    if not tos_data:
        return tos_data
        
    # Remove from learning_outcomes
    tos_data["learning_outcomes"] = [
        o for o in tos_data.get("learning_outcomes", [])
        if o.get("id") != outcome_id
    ]
    
    # Remove from tos_matrix for each Bloom level
    tos_matrix = tos_data.get("tos_matrix", {})
    outcome_key = str(outcome_id)
    
    for bloom_level in tos_matrix:
        if outcome_key in tos_matrix[bloom_level]:
            del tos_matrix[bloom_level][outcome_key]
        # Also try numeric version
        if outcome_id in tos_matrix[bloom_level]:
            del tos_matrix[bloom_level][outcome_id]
    
    # Recalculate total_items
    total = 0
    for bloom_level in tos_matrix:
        for item_count in tos_matrix[bloom_level].values():
            total += item_count
    tos_data["total_items"] = total
    
    return tos_data


def calculate_mixed_distribution_slots(tos_data, distribution):
    """Convert mixed type distribution to assigned slots."""
    try:
        total_slots_needed = tos_data.get("total_items", 0)
        total_slots_in_dist = sum(d.get("items", 0) for d in distribution.values())
        
        if total_slots_in_dist != total_slots_needed:
            return False, f"Distribution items ({total_slots_in_dist}) must equal TOS total ({total_slots_needed})"
        
        outcomes = tos_data.get("learning_outcomes", [])
        tos_matrix = tos_data.get("tos_matrix", {})
        
        # Create a list of all type slots based on distribution
        type_slots = []
        for q_type, config in distribution.items():
            for _ in range(int(config.get("items", 0))):
                type_slots.append({
                    "type": q_type,
                    "points": float(config.get("points_per_item", 1.0))
                })
        
        # Shuffle type slots for randomness
        random.shuffle(type_slots)
        
        # Create assigned slots
        assigned_slots = []
        slot_index = 0
        
        for bloom in ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]:
            bloom_row = tos_matrix.get(bloom, {})
            for outcome in outcomes:
                outcome_id = outcome.get("id", outcome.get("_id"))
                outcome_text = outcome.get("text", outcome.get("description"))
                
                # Get count (handle both string and int keys)
                count = bloom_row.get(outcome_id, bloom_row.get(str(outcome_id), 0))
                
                for _ in range(count):
                    if slot_index < len(type_slots):
                        slot = {
                            "outcome_id": outcome_id,
                            "outcome_text": outcome_text,
                            "bloom_level": bloom,
                            "question_type": type_slots[slot_index]["type"],
                            "points": type_slots[slot_index]["points"]
                        }
                        assigned_slots.append(slot)
                        slot_index += 1
        
        return True, assigned_slots
        
    except Exception as e:
        return False, f"Distribution error: {str(e)}"


# ======================================================
# TESTS
# ======================================================

def test_delete_outcome():
    """Test deleting an outcome and matrix update."""
    print("\n" + "="*60)
    print("TEST 1: Delete Outcome and Update Matrix")
    print("="*60)
    
    # Create a copy of sample data
    tos_data = json.loads(json.dumps(SAMPLE_TOS))
    
    print(f"\nBefore deletion:")
    print(f"  Learning outcomes: {len(tos_data['learning_outcomes'])}")
    print(f"  Total items: {tos_data['total_items']}")
    
    # Delete outcome with id=2
    tos_data = delete_outcome_from_tos(tos_data, 2)
    
    print(f"\nAfter deleting outcome 2:")
    print(f"  Learning outcomes: {len(tos_data['learning_outcomes'])}")
    print(f"  Outcome IDs: {[o['id'] for o in tos_data['learning_outcomes']]}")
    print(f"  Total items: {tos_data['total_items']}")
    
    # Verify
    outcome_ids = [o['id'] for o in tos_data['learning_outcomes']]
    assert 2 not in outcome_ids, "Outcome 2 should be deleted"
    assert len(tos_data['learning_outcomes']) == 2, "Should have 2 outcomes left"
    
    # Verify matrix column removed
    for bloom_level, outcomes in tos_data['tos_matrix'].items():
        assert 2 not in outcomes, f"Outcome 2 should be removed from {bloom_level}"
        assert '2' not in outcomes, f"Outcome '2' should be removed from {bloom_level}"
    
    # Verify items recalculated
    expected_total = sum(
        sum(tos_data['tos_matrix'][bloom].values())
        for bloom in tos_data['tos_matrix']
    )
    assert tos_data['total_items'] == expected_total, "Total items should match sum of matrix"
    
    print(f"\n✅ TEST 1 PASSED: Outcome deleted correctly, matrix updated, totals recalculated")


def test_mixed_distribution():
    """Test creating mixed distribution slots."""
    print("\n" + "="*60)
    print("TEST 2: Mixed Distribution to Slots Conversion")
    print("="*60)
    
    # Create a copy of sample data
    tos_data = json.loads(json.dumps(SAMPLE_TOS))
    
    distribution = {
        "MCQ": {"items": 10, "points_per_item": 1.0},
        "Essay": {"items": 5, "points_per_item": 2.0},
        "Problem Solving": {"items": 5, "points_per_item": 2.0}
    }
    
    print(f"\nTOS total items: {tos_data['total_items']}")
    print(f"Distribution total: {sum(d['items'] for d in distribution.values())}")
    
    success, result = calculate_mixed_distribution_slots(tos_data, distribution)
    
    if success:
        assigned_slots = result
        print(f"\n✅ Generated {len(assigned_slots)} assigned slots")
        
        # Verify counts
        type_counts = {}
        for slot in assigned_slots:
            q_type = slot['question_type']
            type_counts[q_type] = type_counts.get(q_type, 0) + 1
        
        print(f"\nSlot distribution:")
        for q_type in sorted(type_counts.keys()):
            expected = distribution[q_type]['items']
            actual = type_counts[q_type]
            match = "✓" if actual == expected else "✗"
            print(f"  {q_type}: {actual}/{expected} {match}")
        
        # Verify all outcomes covered
        outcome_ids_in_slots = set(s['outcome_id'] for s in assigned_slots)
        expected_ids = set(o['id'] for o in tos_data['learning_outcomes'])
        
        print(f"\nOutcome coverage:")
        print(f"  Expected: {sorted(expected_ids)}")
        print(f"  Actual: {sorted(outcome_ids_in_slots)}")
        assert outcome_ids_in_slots == expected_ids, "All outcomes should be in slots"
        
        print(f"\n✅ TEST 2 PASSED: Mixed distribution created successfully")
    else:
        print(f"\n❌ TEST 2 FAILED: {result}")
        sys.exit(1)


def test_mixed_distribution_mismatch():
    """Test error handling when distribution doesn't match total."""
    print("\n" + "="*60)
    print("TEST 3: Mismatch Detection")
    print("="*60)
    
    tos_data = json.loads(json.dumps(SAMPLE_TOS))
    
    # Wrong total
    distribution = {
        "MCQ": {"items": 10, "points_per_item": 1.0},
        "Essay": {"items": 3, "points_per_item": 2.0}  # Total = 13, needs 20
    }
    
    success, result = calculate_mixed_distribution_slots(tos_data, distribution)
    
    if not success:
        print(f"✅ Correctly detected mismatch: {result}")
        print(f"✅ TEST 3 PASSED: Error handling works")
    else:
        print(f"❌ TEST 3 FAILED: Should have detected mismatch")
        sys.exit(1)


if __name__ == "__main__":
    print("\n" + "="*60)
    print("EDITABLE TOS FEATURE TESTS")
    print("="*60)
    
    try:
        test_delete_outcome()
        test_mixed_distribution()
        test_mixed_distribution_mismatch()
        
        print("\n" + "="*60)
        print("✅ ALL TESTS PASSED")
        print("="*60 + "\n")
        
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ UNEXPECTED ERROR: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
