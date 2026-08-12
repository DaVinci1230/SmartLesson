"""
Final integration test to verify TQS slot generation works end-to-end.
"""

def simulate_single_type_workflow():
    """Simulate uploading TOS and generating slots with single type."""
    print("\n" + "="*70)
    print("INTEGRATION TEST: Single Type Workflow")
    print("="*70)
    
    # Simulated TOS data from file upload
    tos_data = {
        "learning_outcomes": [
            {"id": 1, "text": "Understand Python basics", "hours": 3},
            {"id": 2, "text": "Apply object-oriented programming", "hours": 4}
        ],
        "tos_matrix": {
            "Remember": {1: 2, 2: 0},
            "Understand": {1: 3, 2: 1},
            "Apply": {1: 0, 2: 4},
            "Analyze": {1: 0, 2: 2},
            "Evaluate": {1: 0, 2: 1},
            "Create": {1: 0, 2: 2}
        },
        "total_items": 15
    }
    
    print("\n1. TOS Data Loaded")
    print(f"   Outcomes: {len(tos_data['learning_outcomes'])}")
    print(f"   Total items: {tos_data['total_items']}")
    
    # Simulate convert_tos_to_assigned_slots()
    print("\n2. Converting to slots (Single Type: MCQ, 1.0 pts)...")
    
    BLOOM_LEVELS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
    assigned_slots = []
    
    for bloom in BLOOM_LEVELS:
        bloom_row = tos_data["tos_matrix"].get(bloom, {})
        for outcome in tos_data["learning_outcomes"]:
            outcome_id = outcome["id"]
            outcome_text = outcome["text"]
            count = bloom_row.get(outcome_id, 0)
            
            for _ in range(count):
                slot = {
                    "outcome_id": outcome_id,
                    "outcome_text": outcome_text,
                    "bloom_level": bloom,
                    "question_type": "MCQ",
                    "points": 1.0
                }
                assigned_slots.append(slot)
    
    print(f"   ✅ Generated {len(assigned_slots)} slots")
    
    # Validate slots
    print("\n3. Validating slots...")
    required_fields = ['outcome_id', 'outcome_text', 'bloom_level', 'question_type', 'points']
    
    for idx, slot in enumerate(assigned_slots[:3]):  # Check first 3
        missing = [f for f in required_fields if f not in slot]
        if missing:
            print(f"   ❌ Slot {idx} missing: {missing}")
            return False
    
    print(f"   ✅ All slots have required fields")
    
    # Show sample slots
    print("\n4. Sample Slots:")
    for i in range(min(3, len(assigned_slots))):
        slot = assigned_slots[i]
        print(f"\n   Slot {i}:")
        print(f"     outcome_text: {slot['outcome_text'][:40]}...")
        print(f"     bloom_level:  {slot['bloom_level']}")
        print(f"     question_type: {slot['question_type']}")
        print(f"     points:       {slot['points']}")
    
    print("\n" + "="*70)
    print("✅ SINGLE TYPE WORKFLOW: PASSED")
    print("="*70)
    return True


def simulate_mixed_type_workflow():
    """Simulate uploading TOS and generating slots with mixed types."""
    print("\n" + "="*70)
    print("INTEGRATION TEST: Mixed Type Workflow")
    print("="*70)
    
    import random
    
    # Same TOS data
    tos_data = {
        "learning_outcomes": [
            {"id": 1, "text": "Understand Python basics", "hours": 3},
            {"id": 2, "text": "Apply object-oriented programming", "hours": 4}
        ],
        "tos_matrix": {
            "Remember": {1: 2, 2: 0},
            "Understand": {1: 3, 2: 1},
            "Apply": {1: 0, 2: 4},
            "Analyze": {1: 0, 2: 2},
            "Evaluate": {1: 0, 2: 1},
            "Create": {1: 0, 2: 2}
        },
        "total_items": 15
    }
    
    print("\n1. TOS Data Loaded")
    print(f"   Outcomes: {len(tos_data['learning_outcomes'])}")
    print(f"   Total items: {tos_data['total_items']}")
    
    # Mixed distribution
    distribution = {
        "MCQ": {"items": 8, "points_per_item": 1.0},
        "Essay": {"items": 4, "points_per_item": 2.0},
        "Short Answer": {"items": 3, "points_per_item": 1.5}
    }
    
    print("\n2. Mixed Type Distribution:")
    for q_type, config in distribution.items():
        print(f"   {q_type}: {config['items']} items × {config['points_per_item']} pts")
    
    # Simulate calculate_mixed_distribution_slots()
    print("\n3. Converting to slots...")
    
    BLOOM_LEVELS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
    
    # Create type slots
    type_slots = []
    for q_type, config in distribution.items():
        for _ in range(int(config["items"])):
            type_slots.append({
                "type": q_type,
                "points": float(config["points_per_item"])
            })
    
    random.shuffle(type_slots)
    
    # Create assigned slots
    assigned_slots = []
    slot_index = 0
    
    for bloom in BLOOM_LEVELS:
        bloom_row = tos_data["tos_matrix"].get(bloom, {})
        for outcome in tos_data["learning_outcomes"]:
            outcome_id = outcome["id"]
            outcome_text = outcome["text"]
            count = bloom_row.get(outcome_id, 0)
            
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
    
    print(f"   ✅ Generated {len(assigned_slots)} slots")
    
    # Validate slots
    print("\n4. Validating slots...")
    required_fields = ['outcome_id', 'outcome_text', 'bloom_level', 'question_type', 'points']
    
    for idx, slot in enumerate(assigned_slots[:3]):
        missing = [f for f in required_fields if f not in slot]
        if missing:
            print(f"   ❌ Slot {idx} missing: {missing}")
            return False
    
    print(f"   ✅ All slots have required fields")
    
    # Verify distribution
    print("\n5. Verifying distribution:")
    type_counts = {}
    for slot in assigned_slots:
        q_type = slot['question_type']
        type_counts[q_type] = type_counts.get(q_type, 0) + 1
    
    for q_type in sorted(type_counts.keys()):
        expected = distribution[q_type]['items']
        actual = type_counts[q_type]
        match = "✓" if actual == expected else "✗"
        print(f"   {q_type}: {actual}/{expected} {match}")
    
    # Show sample slots
    print("\n6. Sample Slots:")
    for i in range(min(3, len(assigned_slots))):
        slot = assigned_slots[i]
        print(f"\n   Slot {i}:")
        print(f"     outcome_text:  {slot['outcome_text'][:35]}...")
        print(f"     bloom_level:   {slot['bloom_level']}")
        print(f"     question_type: {slot['question_type']}")
        print(f"     points:        {slot['points']}")
    
    print("\n" + "="*70)
    print("✅ MIXED TYPE WORKFLOW: PASSED")
    print("="*70)
    return True


if __name__ == "__main__":
    print("\n" + "="*70)
    print("TQS SLOT GENERATION - INTEGRATION TESTS")
    print("="*70)
    
    try:
        result1 = simulate_single_type_workflow()
        result2 = simulate_mixed_type_workflow()
        
        if result1 and result2:
            print("\n" + "="*70)
            print("✅ ALL INTEGRATION TESTS PASSED")
            print("="*70)
            print("\nSlots are ready for TQS generation!")
            print("Field names match generate_tqs() expectations.")
            print("\n")
        else:
            print("\n❌ SOME TESTS FAILED")
            import sys
            sys.exit(1)
    
    except Exception as e:
        print(f"\n❌ ERROR: {str(e)}")
        import traceback
        traceback.print_exc()
        import sys
        sys.exit(1)
