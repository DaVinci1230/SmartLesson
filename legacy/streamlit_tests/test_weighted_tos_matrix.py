"""
Test weighted TOS matrix generation from assigned slots.
"""

from services.tos_service import (
    generate_tos_from_assigned_slots,
    compute_tos_totals
)

print("\n" + "="*70)
print("WEIGHTED TOS MATRIX GENERATION - VERIFICATION TEST")
print("="*70)

# Test data: assigned slots from soft-mapping
assigned_slots = [
    # Remember level - mostly MCQ (1 pt each)
    {"outcome_id": 0, "outcome_text": "Understand concepts", "bloom_level": "Remember", "question_type": "MCQ", "points": 1},
    {"outcome_id": 0, "outcome_text": "Understand concepts", "bloom_level": "Remember", "question_type": "MCQ", "points": 1},
    {"outcome_id": 0, "outcome_text": "Understand concepts", "bloom_level": "Remember", "question_type": "MCQ", "points": 1},
    {"outcome_id": 1, "outcome_text": "Apply procedures", "bloom_level": "Remember", "question_type": "MCQ", "points": 1},
    {"outcome_id": 1, "outcome_text": "Apply procedures", "bloom_level": "Remember", "question_type": "MCQ", "points": 1},
    
    # Apply level - mixed types with different points
    {"outcome_id": 0, "outcome_text": "Understand concepts", "bloom_level": "Apply", "question_type": "MCQ", "points": 1},
    {"outcome_id": 0, "outcome_text": "Understand concepts", "bloom_level": "Apply", "question_type": "MCQ", "points": 1},
    {"outcome_id": 0, "outcome_text": "Understand concepts", "bloom_level": "Apply", "question_type": "Problem Solving", "points": 3},
    {"outcome_id": 1, "outcome_text": "Apply procedures", "bloom_level": "Apply", "question_type": "Problem Solving", "points": 3},
    
    # Analyze level - Essay items (5 pts)
    {"outcome_id": 0, "outcome_text": "Understand concepts", "bloom_level": "Analyze", "question_type": "Essay", "points": 5},
    {"outcome_id": 1, "outcome_text": "Apply procedures", "bloom_level": "Analyze", "question_type": "Essay", "points": 5},
    {"outcome_id": 1, "outcome_text": "Apply procedures", "bloom_level": "Analyze", "question_type": "Essay", "points": 5},
]

print("\n" + "Input: 12 assigned slots")
print("-"*70)
print("\nSlot breakdown:")
print("  Remember: 3 MCQ(1pt) from O0, 2 MCQ(1pt) from O1 = 5 items, 5 pts")
print("  Apply:    2 MCQ(1pt) + 1 PS(3pt) = 3 items, 5 pts from O0")
print("            1 PS(3pt) = 1 item, 3 pts from O1")
print("  Analyze:  1 Essay(5pt) from O0, 2 Essay(5pt) = 3 items, 15 pts from O1")

# Generate weighted TOS matrices
print("\n" + "Generating weighted TOS matrices...")
items_matrix, bloom_totals, points_matrix = generate_tos_from_assigned_slots(assigned_slots)

print("\n" + "-"*70)
print("RESULTS: Items Matrix (how many questions per outcome/bloom)")
print("-"*70)

for bloom in ["Remember", "Apply", "Analyze"]:
    if bloom in items_matrix:
        print(f"\n{bloom}:")
        for outcome_id, count in items_matrix[bloom].items():
            print(f"  Outcome {outcome_id}: {count} items")

print("\n" + "-"*70)
print("RESULTS: Points Matrix (total points per outcome/bloom)")
print("-"*70)

for bloom in ["Remember", "Apply", "Analyze"]:
    if bloom in points_matrix:
        print(f"\n{bloom}:")
        for outcome_id, points in points_matrix[bloom].items():
            print(f"  Outcome {outcome_id}: {points} points")

# Compute totals
print("\n" + "-"*70)
print("RESULTS: Totals (TOTAL row)")
print("-"*70)

total_items, total_points, items_by_bloom, points_by_bloom = compute_tos_totals(items_matrix, points_matrix)

print(f"\nTotal Items: {total_items} (expected 12)")
assert total_items == 12, f"Expected 12, got {total_items}"

print(f"Total Points: {total_points} (expected 28)")
assert total_points == 28, f"Expected 28, got {total_points}"

print(f"\nBy Bloom Level:")
for bloom in ["Remember", "Apply", "Analyze"]:
    if bloom in items_by_bloom:
        items = items_by_bloom[bloom]
        points = points_by_bloom[bloom]
        print(f"  {bloom}: {items} items, {points} points")

# Verification checks
print("\n" + "-"*70)
print("VERIFICATION CHECKS")
print("-"*70)

checks = [
    ("Total items matches slot count", total_items == 12),
    ("Total points computed correctly", total_points == 28),
    ("Remember: 5 items", items_by_bloom.get("Remember", 0) == 5),
    ("Remember: 5 points", points_by_bloom.get("Remember", 0) == 5),
    ("Apply: 4 items", items_by_bloom.get("Apply", 0) == 4),
    ("Apply: 8 points", points_by_bloom.get("Apply", 0) == 8),
    ("Analyze: 3 items", items_by_bloom.get("Analyze", 0) == 3),
    ("Analyze: 15 points", points_by_bloom.get("Analyze", 0) == 15),
    ("Points ≠ Items (weighted!)", total_points != total_items),
]

all_passed = True
for check_name, result in checks:
    status = "✓" if result else "✗"
    print(f"{status} {check_name}")
    if not result:
        all_passed = False

print("\n" + "="*70)
if all_passed:
    print("✅ ALL CHECKS PASSED - Weighted TOS Matrix Generation Works!")
    print("\nKey insight: Items (12) ≠ Points (28) due to weighted question types")
    print("- MCQ: 1 point each")
    print("- Problem Solving: 3 points each")
    print("- Essay: 5 points each")
    print("\nTOS matrix now reflects ACTUAL exam structure with weighted scoring!")
else:
    print("❌ SOME CHECKS FAILED - Review above")
print("="*70 + "\n")
