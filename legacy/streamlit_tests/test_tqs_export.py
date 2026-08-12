"""
Test TQS Export Functionality
Tests DOCX, PDF, and CSV export generation
"""

import sys
from services.tqs_export_service import tqs_export_service

# Sample test questions
sample_questions = [
    {
        "question_number": 1,
        "question_text": "What is the capital of France?",
        "type": "MCQ",
        "choices": ["London", "Paris", "Berlin", "Madrid"],
        "correct_answer": "B",
        "bloom_level": "Remember",
        "bloom": "Remember",
        "points": 1,
        "outcome_text": "Identify capital cities of European countries",
        "learning_outcome": "Identify capital cities of European countries"
    },
    {
        "question_number": 2,
        "question_text": "Explain the concept of recursion in programming.",
        "type": "Short Answer",
        "answer_key": "Recursion is when a function calls itself to solve a problem by breaking it down into smaller instances.",
        "bloom_level": "Understand",
        "bloom": "Understand",
        "points": 3,
        "outcome_text": "Understand programming concepts",
        "learning_outcome": "Understand programming concepts"
    },
    {
        "question_number": 3,
        "question_text": "Discuss the impact of climate change on global agriculture.",
        "type": "Essay",
        "sample_answer": "Students should discuss temperature changes, rainfall patterns, crop yields, and adaptation strategies.",
        "bloom_level": "Analyze",
        "bloom": "Analyze",
        "points": 10,
        "outcome_text": "Analyze environmental impacts",
        "learning_outcome": "Analyze environmental impacts"
    },
    {
        "question_number": 4,
        "question_text": "Which of the following is NOT a Python data type?",
        "type": "MCQ",
        "choices": ["List", "Dictionary", "Array", "Tuple"],
        "correct_answer": "C",
        "bloom_level": "Apply",
        "bloom": "Apply",
        "points": 2,
        "outcome_text": "Apply knowledge of Python data types",
        "learning_outcome": "Apply knowledge of Python data types"
    }
]

def test_docx_export():
    """Test DOCX export."""
    print("\n🔹 Testing DOCX Export...")
    try:
        docx_buffer = tqs_export_service.export_to_docx(
            questions=sample_questions,
            course_name="CS101 - Introduction to Computer Science",
            exam_title="Midterm Examination",
            exam_term="Fall 2026",
            instructor_name="Dr. Smith"
        )
        
        # Check if buffer is not empty
        if docx_buffer.getbuffer().nbytes > 0:
            print(f"   ✅ DOCX generated successfully! Size: {docx_buffer.getbuffer().nbytes} bytes")
            
            # Save to file for manual inspection
            with open("test_export.docx", "wb") as f:
                f.write(docx_buffer.getvalue())
            print("   📄 File saved as: test_export.docx")
            return True
        else:
            print("   ❌ DOCX buffer is empty")
            return False
    except Exception as e:
        print(f"   ❌ DOCX Export Failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def test_pdf_export():
    """Test PDF export."""
    print("\n🔹 Testing PDF Export...")
    try:
        pdf_buffer = tqs_export_service.export_to_pdf(
            questions=sample_questions,
            course_name="CS101 - Introduction to Computer Science",
            exam_title="Midterm Examination",
            exam_term="Fall 2026",
            instructor_name="Dr. Smith"
        )
        
        # Check if buffer is not empty
        if pdf_buffer.getbuffer().nbytes > 0:
            print(f"   ✅ PDF generated successfully! Size: {pdf_buffer.getbuffer().nbytes} bytes")
            
            # Save to file for manual inspection
            with open("test_export.pdf", "wb") as f:
                f.write(pdf_buffer.getvalue())
            print("   📄 File saved as: test_export.pdf")
            return True
        else:
            print("   ❌ PDF buffer is empty")
            return False
    except Exception as e:
        print(f"   ❌ PDF Export Failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def test_csv_export():
    """Test CSV export."""
    print("\n🔹 Testing CSV Export...")
    try:
        csv_buffer = tqs_export_service.export_to_csv(
            questions=sample_questions
        )
        
        # Check if buffer has content
        csv_content = csv_buffer.getvalue()
        if len(csv_content) > 0:
            print(f"   ✅ CSV generated successfully! Size: {len(csv_content)} characters")
            
            # Save to file for manual inspection
            with open("test_export.csv", "w", encoding="utf-8") as f:
                f.write(csv_content)
            print("   📄 File saved as: test_export.csv")
            
            # Show first few lines
            lines = csv_content.split('\n')[:3]
            print("\n   Preview:")
            for line in lines:
                print(f"   {line[:100]}...")
            
            return True
        else:
            print("   ❌ CSV buffer is empty")
            return False
    except Exception as e:
        print(f"   ❌ CSV Export Failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def test_exam_metadata():
    """Test metadata extraction."""
    print("\n🔹 Testing Metadata Extraction...")
    try:
        metadata = tqs_export_service.get_exam_metadata(sample_questions)
        
        print(f"   Total Questions: {metadata['total_questions']}")
        print(f"   Total Points: {metadata['total_points']}")
        print(f"   Question Types: {metadata['question_types']}")
        print(f"   Bloom Levels: {metadata['bloom_levels']}")
        
        if metadata['total_questions'] == 4 and metadata['total_points'] == 16:
            print("   ✅ Metadata extracted correctly!")
            return True
        else:
            print("   ❌ Metadata mismatch")
            return False
    except Exception as e:
        print(f"   ❌ Metadata Extraction Failed: {str(e)}")
        return False

def main():
    """Run all export tests."""
    print("="*60)
    print("   TQS EXPORT SERVICE TEST SUITE")
    print("="*60)
    
    results = {
        "DOCX Export": test_docx_export(),
        "PDF Export": test_pdf_export(),
        "CSV Export": test_csv_export(),
        "Metadata Extraction": test_exam_metadata()
    }
    
    print("\n" + "="*60)
    print("   TEST SUMMARY")
    print("="*60)
    
    for test_name, passed in results.items():
        status = "✅ PASSED" if passed else "❌ FAILED"
        print(f"{test_name:.<40} {status}")
    
    all_passed = all(results.values())
    
    print("\n" + "="*60)
    if all_passed:
        print("   🎉 ALL TESTS PASSED!")
        print("   Export functionality is working correctly.")
        print("\n   Generated files:")
        print("   - test_export.docx")
        print("   - test_export.pdf")
        print("   - test_export.csv")
    else:
        print("   ⚠️  SOME TESTS FAILED")
        print("   Please check the error messages above.")
    print("="*60)
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
