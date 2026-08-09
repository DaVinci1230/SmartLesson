"""
Question API Service Module

This module provides API-ready functions for CRUD operations on test questions.
Currently works with session state but designed to be easily adapted for database storage.

Future: Can be converted to FastAPI/Flask endpoints for true REST API.
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from services.tqs_service import generate_question_with_gemini, get_tqs_statistics

logger = logging.getLogger(__name__)


class QuestionAPIService:
    """
    Service class for managing test questions.

    The 'session_state' storage backend accesses its store using consistent
    dict-style get/set (`.get(key, default)` and `store[key] = value`), not
    attribute access. Streamlit's st.session_state supports both styles, so
    it works unchanged; a plain dict scoped per request/exam works too, which
    is what a FastAPI endpoint should pass in. This can be further adapted to
    a real database by changing the storage backend.
    """
    
    def __init__(self, storage_backend='session_state'):
        """
        Initialize the question API service.
        
        Args:
            storage_backend: 'session_state' or 'database' (future)
        """
        self.storage_backend = storage_backend
    
    def get_all_questions(self, session_state) -> List[Dict[str, Any]]:
        """
        Retrieve all questions from storage.
        
        Args:
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Returns:
            List of question dictionaries
        """
        if self.storage_backend == 'session_state':
            return session_state.get('generated_tqs', [])
        # Future: Add database query here
        return []
    
    def get_question_by_id(self, question_id: int, session_state) -> Optional[Dict[str, Any]]:
        """
        Retrieve a single question by ID.
        
        Args:
            question_id: Question number/ID
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Returns:
            Question dictionary or None if not found
        """
        questions = self.get_all_questions(session_state)
        for q in questions:
            if q.get('question_number') == question_id:
                return q
        return None
    
    def get_question_by_index(self, index: int, session_state) -> Optional[Dict[str, Any]]:
        """
        Retrieve a single question by array index.
        
        Args:
            index: Array index (0-based)
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Returns:
            Question dictionary or None if not found
        """
        questions = self.get_all_questions(session_state)
        if 0 <= index < len(questions):
            return questions[index]
        return None
    
    def create_question(self, question_data: Dict[str, Any], session_state) -> bool:
        """
        Create a new question.
        
        Args:
            question_data: Dictionary containing question fields
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Returns:
            True if successful, False otherwise
        """
        if self.storage_backend == 'session_state':
            questions = self.get_all_questions(session_state)
            
            # Assign question number
            if questions:
                question_data['question_number'] = max(q['question_number'] for q in questions) + 1
            else:
                question_data['question_number'] = 1
            
            # Add timestamp
            question_data['created_at'] = datetime.now().isoformat()
            question_data['updated_at'] = datetime.now().isoformat()
            
            questions.append(question_data)
            session_state['generated_tqs'] = questions
            
            # Recalculate statistics
            session_state['tqs_stats'] = get_tqs_statistics(questions)
            return True
        
        # Future: Add database insert here
        return False
    
    def update_question(self, question_index: int, updated_data: Dict[str, Any], session_state) -> bool:
        """
        Update an existing question by index.
        
        Args:
            question_index: Array index (0-based)
            updated_data: Dictionary with fields to update
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Returns:
            True if successful, False otherwise
        """
        if self.storage_backend == 'session_state':
            questions = self.get_all_questions(session_state)
            
            if 0 <= question_index < len(questions):
                # Add update timestamp
                updated_data['updated_at'] = datetime.now().isoformat()
                
                # Update question
                questions[question_index].update(updated_data)
                session_state['generated_tqs'] = questions
                
                # Recalculate statistics
                session_state['tqs_stats'] = get_tqs_statistics(questions)
                
                logger.info(f"Updated question at index {question_index}")
                return True
            else:
                logger.error(f"Question index {question_index} out of range")
                return False
        
        # Future: Add database update here
        return False
    
    def delete_question(self, question_index: int, session_state) -> bool:
        """
        Delete a question by index.
        
        Args:
            question_index: Array index (0-based)
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Returns:
            True if successful, False otherwise
        """
        if self.storage_backend == 'session_state':
            questions = self.get_all_questions(session_state)
            
            if 0 <= question_index < len(questions):
                # Remove question
                deleted_q = questions.pop(question_index)
                
                # Renumber remaining questions
                for i, q in enumerate(questions):
                    q['question_number'] = i + 1
                
                session_state['generated_tqs'] = questions
                
                # Recalculate statistics
                session_state['tqs_stats'] = get_tqs_statistics(questions)
                
                logger.info(f"Deleted question {deleted_q.get('question_number', 'N/A')}")
                return True
            else:
                logger.error(f"Question index {question_index} out of range")
                return False
        
        # Future: Add database delete here
        return False
    
    def regenerate_question(self, question_index: int, api_key: str, session_state) -> bool:
        """
        Regenerate a question using AI.
        
        Args:
            question_index: Array index (0-based)
            api_key: Gemini API key
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Returns:
            True if successful, False otherwise
        """
        questions = self.get_all_questions(session_state)
        
        if 0 <= question_index < len(questions):
            old_question = questions[question_index]
            
            # Create a slot from the existing question
            slot = {
                "slot_id": old_question.get("slot_id"),
                "outcome_id": old_question.get("outcome_id", 0),
                "outcome_text": old_question.get("outcome_text", old_question.get("learning_outcome", "")),
                "bloom_level": old_question.get("bloom_level", old_question.get("bloom", "Remember")),
                "question_type": old_question.get("question_type", old_question.get("type", "MCQ")),
                "points": old_question.get("points", 1)
            }
            
            # Generate new question
            logger.info(f"Regenerating question at index {question_index}")
            new_question = generate_question_with_gemini(slot, api_key)
            
            if new_question:
                # Preserve metadata
                new_question['question_number'] = old_question['question_number']
                new_question['created_at'] = old_question.get('created_at', datetime.now().isoformat())
                new_question['updated_at'] = datetime.now().isoformat()
                new_question['regenerated'] = True
                
                questions[question_index] = new_question
                session_state['generated_tqs'] = questions
                
                # Recalculate statistics
                session_state['tqs_stats'] = get_tqs_statistics(questions)
                
                logger.info(f"Successfully regenerated question {new_question['question_number']}")
                return True
            else:
                logger.error(f"Failed to generate new question for index {question_index}")
                return False
        else:
            logger.error(f"Question index {question_index} out of range")
            return False
    
    def bulk_update_questions(self, updates: List[Dict[str, Any]], session_state) -> Dict[str, Any]:
        """
        Update multiple questions in one operation.
        
        Args:
            updates: List of dicts with 'index' and 'data' keys
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Returns:
            Dictionary with success count and errors
        """
        results = {
            'success_count': 0,
            'error_count': 0,
            'errors': []
        }
        
        for update in updates:
            index = update.get('index')
            data = update.get('data')
            
            if index is not None and data:
                if self.update_question(index, data, session_state):
                    results['success_count'] += 1
                else:
                    results['error_count'] += 1
                    results['errors'].append(f"Failed to update question at index {index}")
            else:
                results['error_count'] += 1
                results['errors'].append(f"Invalid update data: {update}")
        
        return results
    
    def update_question_validated(
        self, 
        question_index: int, 
        update_data: Dict[str, Any], 
        session_state
    ) -> Dict[str, Any]:
        """
        Update a single question with validation.
        
        This is the recommended method for API endpoints as it includes
        comprehensive validation and returns detailed results.
        
        Args:
            question_index: Array index (0-based)
            update_data: Dictionary with fields to update
            session_state: dict-like store supporting .get(key, default) and
                item assignment (e.g. Streamlit's st.session_state, or a plain dict
                scoped per request/exam)
        
        Expected update_data fields:
            - question_text: str (optional)
            - choices: List[str] (optional, MCQ only, must have 4 items)
            - correct_answer: str (optional, MCQ only, must be A/B/C/D)
            - bloom_level: str (optional, must be valid Bloom level)
            - points: float (optional, must be > 0)
            - answer_key: str (optional, Short Answer only)
            - sample_answer: str (optional, Essay/Problem/Drawing only)
        
        Returns:
            Dictionary with:
                - success: bool
                - message: str
                - data: Dict (updated question) or None
                - errors: List[str]
        """
        result = {
            'success': False,
            'message': '',
            'data': None,
            'errors': []
        }
        
        # Get current question
        questions = self.get_all_questions(session_state)
        
        if question_index < 0 or question_index >= len(questions):
            result['message'] = f'Question index {question_index} out of range'
            result['errors'].append('Invalid question index')
            return result
        
        current_question = questions[question_index]
        question_type = current_question.get('type', current_question.get('question_type', 'MCQ'))
        
        # Validation
        valid_bloom_levels = ['Remember', 'Understand', 'Apply', 'Analyze', 'Evaluate', 'Create']
        
        # Validate bloom_level if provided
        if 'bloom_level' in update_data:
            if update_data['bloom_level'] not in valid_bloom_levels:
                result['errors'].append(
                    f"Invalid bloom_level: {update_data['bloom_level']}. "
                    f"Must be one of: {', '.join(valid_bloom_levels)}"
                )
        
        # Validate points if provided
        if 'points' in update_data:
            try:
                points = float(update_data['points'])
                if points <= 0:
                    result['errors'].append('Points must be greater than 0')
                elif points > 100:
                    result['errors'].append('Points cannot exceed 100')
            except (ValueError, TypeError):
                result['errors'].append('Points must be a valid number')
        
        # MCQ-specific validation
        if question_type == 'MCQ':
            # Validate choices if provided
            if 'choices' in update_data:
                choices = update_data['choices']
                if not isinstance(choices, list):
                    result['errors'].append('Choices must be a list')
                elif len(choices) != 4:
                    result['errors'].append('MCQ must have exactly 4 choices')
                elif any(not choice or not str(choice).strip() for choice in choices):
                    result['errors'].append('All choices must be non-empty strings')
            
            # Validate correct_answer if provided
            if 'correct_answer' in update_data:
                answer = update_data['correct_answer']
                if answer not in ['A', 'B', 'C', 'D']:
                    result['errors'].append(
                        f"Invalid correct_answer: {answer}. Must be A, B, C, or D"
                    )
                
                # If choices are being updated, verify answer is valid for new choices
                if 'choices' in update_data:
                    choices = update_data['choices']
                    answer_index = ord(answer) - ord('A')
                    if answer_index >= len(choices):
                        result['errors'].append(
                            f"Correct answer {answer} is out of range for provided choices"
                        )
        
        # If there are validation errors, return early
        if result['errors']:
            result['message'] = 'Validation failed'
            return result
        
        # Prepare clean update data (only modified fields)
        clean_update = {}
        
        # Only include fields that are actually being changed
        if 'question_text' in update_data:
            clean_update['question_text'] = str(update_data['question_text']).strip()
        
        if 'bloom_level' in update_data:
            clean_update['bloom'] = update_data['bloom_level']
            clean_update['bloom_level'] = update_data['bloom_level']
        
        if 'points' in update_data:
            clean_update['points'] = float(update_data['points'])
        
        # Type-specific updates
        if question_type == 'MCQ':
            if 'choices' in update_data:
                clean_update['choices'] = [str(c).strip() for c in update_data['choices']]
            if 'correct_answer' in update_data:
                clean_update['correct_answer'] = update_data['correct_answer']
        
        elif question_type == 'Short Answer':
            if 'answer_key' in update_data:
                clean_update['answer_key'] = str(update_data['answer_key']).strip()
        
        else:  # Essay, Problem Solving, Drawing
            if 'sample_answer' in update_data:
                clean_update['sample_answer'] = str(update_data['sample_answer']).strip()
        
        # Perform update
        if self.update_question(question_index, clean_update, session_state):
            updated_question = self.get_question_by_index(question_index, session_state)
            result['success'] = True
            result['message'] = f'Question {updated_question.get("question_number")} updated successfully'
            result['data'] = updated_question
            logger.info(f"Successfully updated question at index {question_index}")
        else:
            result['message'] = 'Failed to update question'
            result['errors'].append('Update operation failed')
            logger.error(f"Failed to update question at index {question_index}")
        
        return result
