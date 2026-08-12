"""
Quick test to verify AssignedSlot to dictionary conversion.
"""

import sys
sys.path.insert(0, '/home/user/SmartLesson')

from services.tos_slot_assignment_service import AssignedSlot
from services.tqs_service import generate_tqs
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Test 1: AssignedSlot.to_dict() method
print("\n" + "="*60)
print("TEST 1: AssignedSlot.to_dict() method")
print("="*60)

slot = AssignedSlot(
    outcome_id=1,
    outcome_text="Test outcome",
    bloom_level="Remember",
    question_type="MCQ",
    points=5.0
)

slot_dict = slot.to_dict()
print(f"\nAssignedSlot object: {slot}")
print(f"Converted to dict: {slot_dict}")
print(f"\nField names in dict:")
for key in slot_dict.keys():
    print(f"  - {key}: {slot_dict[key]}")

# Verify field names
expected_fields = {'outcome_id', 'outcome_text', 'bloom_level', 'question_type', 'points'}
actual_fields = set(slot_dict.keys())
if expected_fields == actual_fields:
    print(f"\n[PASS] All expected fields present")
else:
    print(f"\n[FAIL] Missing fields: {expected_fields - actual_fields}")

# Test 2: generate_tqs accepts AssignedSlot objects
print("\n" + "="*60)
print("TEST 2: generate_tqs accepts AssignedSlot objects")
print("="*60)

# Create list of AssignedSlot objects
assigned_slots = [
    AssignedSlot(
        outcome_id=1,
        outcome_text="Identify mitosis phases",
        bloom_level="Remember",
        question_type="MCQ",
        points=3.0
    ),
    AssignedSlot(
        outcome_id=2,
        outcome_text="Explain ATP role",
        bloom_level="Understand",
        question_type="Short Answer",
        points=5.0
    ),
    AssignedSlot(
        outcome_id=3,
        outcome_text="Design photosynthesis experiment",
        bloom_level="Create",
        question_type="Essay",
        points=10.0
    )
]

print(f"\nInput: {len(assigned_slots)} AssignedSlot objects")
for idx, slot in enumerate(assigned_slots):
    print(f"  Slot {idx}: {type(slot).__name__}")

try:
    # This will test the conversion logic in generate_tqs
    # It should convert AssignedSlot -> dict before validation
    result = generate_tqs(assigned_slots, "test_key")
    print(f"\n[UNEXPECTED] generate_tqs succeeded (was expecting to fail on API key)")
except ValueError as e:
    if "AssignedSlot" in str(e):
        print(f"\n[FAIL] Still getting AssignedSlot error: {e}")
    else:
        print(f"\n[PASS] Passed AssignedSlot validation")
        print(f"Failed at next step (API call) as expected: {str(e)[:80]}")
except Exception as e:
    # Any other exception (like API-related) means we passed the dict validation
    error_type = type(e).__name__
    error_msg = str(e)
    if "AssignedSlot" in str(error_msg):
        print(f"\n[FAIL] AssignedSlot error: {e}")
    else:
        print(f"\n[PASS] Passed AssignedSlot conversion and validation")
        print(f"Failed at next step ({error_type}): {error_msg[:80]}")

print("\n" + "="*60)
print("TEST COMPLETE")
print("="*60)
