from rest_framework import generics, status, permissions, serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
import os
import difflib
from typing import Tuple
from datetime import datetime
from collections import defaultdict
from .models import Essay, Assignment, AssignmentSubmission, Evaluation, TeacherStudentRelation
from .serializers import (
    EssaySerializer, EssayCreateSerializer, AssignmentSerializer,
    AssignmentSubmissionSerializer, AssignmentSubmissionCreateSerializer,
    EvaluationSerializer, TeacherStudentRelationSerializer,
    StudentDashboardSerializer
)

User = get_user_model()

class DocumentComparator:
    @staticmethod
    def tag_word_diff(line1: str, line2: str) -> Tuple[str, str]:
        diff = difflib.ndiff(line1.split(), line2.split())
        tagged_line1, tagged_line2 = [], []
        
        for word in diff:
            if word.startswith('- '):
                tagged_line1.append(f"<del>{word[2:]}</del>")
            elif word.startswith('+ '):
                tagged_line2.append(f"<ins>{word[2:]}</ins>")
            elif word.startswith('  '):
                word_clean = word[2:]
                tagged_line1.append(word_clean)
                tagged_line2.append(word_clean)
        return ' '.join(tagged_line1), ' '.join(tagged_line2)

class DocumentProcessor:
    @staticmethod
    def extract_text_from_file(file):
        """Extract text from uploaded file using the same logic as models"""
        try:
            file_extension = os.path.splitext(file.name)[1].lower()
            
            if file_extension == '.txt':
                return file.read().decode('utf-8')
            elif file_extension in ['.docx', '.doc']:
                # Use python-docx to extract text
                try:
                    from docx import Document
                    doc = Document(file)
                    text = ""
                    for paragraph in doc.paragraphs:
                        text += paragraph.text + "\n"
                    return text.strip()
                except ImportError:
                    return f"DOCX processing not available. File uploaded: {file.name}"
            elif file_extension == '.pdf':
                # Use pypdf to extract text
                try:
                    import pypdf
                    text = ""
                    pdf_reader = pypdf.PdfReader(file)
                    for page in pdf_reader.pages:
                        text += page.extract_text() + "\n"
                    return text.strip()
                except ImportError:
                    return f"PDF processing not available. File uploaded: {file.name}"
            else:
                return f"Unsupported file type: {file_extension}. Please upload PDF, DOCX, or TXT files."
        except Exception as e:
            return f"Error reading file: {str(e)}. Please check your file and try again."
    
    @staticmethod
    def extract_lines(file):
        """Extract lines from file for comparison"""
        text = DocumentProcessor.extract_text_from_file(file)
        return text.split('\n') if text else []

# Initialize processors
comparator = DocumentComparator()
doc_processor = DocumentProcessor()

class IsStudentPermission(permissions.BasePermission):
    """Permission to check if user is a student"""
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == 'student'

class StudentDashboardView(APIView):
    permission_classes = [IsStudentPermission]
    
    def get(self, request):
        student = request.user
        
        # Get basic statistics
        total_essays = student.essays.count()
        total_assignments = student.submissions.count()
        
        # Get teacher feedback count (both essays and assignments reviewed by teachers)
        teacher_feedback_count = Evaluation.objects.filter(
            Q(essay__student=student) | Q(assignment_submission__student=student),
            evaluated_by_teacher__isnull=False
        ).count()
        
        # Calculate average score from teacher-reviewed items only
        teacher_evals = Evaluation.objects.filter(
            Q(essay__student=student) | Q(assignment_submission__student=student),
            evaluated_by_teacher__isnull=False,
            teacher_grammar_score__isnull=False,
            teacher_clarity_score__isnull=False,
            teacher_arguments_score__isnull=False,
            teacher_vocabulary_score__isnull=False
        )
        
        total_scores = []
        for eval in teacher_evals:
            total_score = eval.total_teacher_score
            if total_score is not None:
                total_scores.append(total_score)
        
        average_score = sum(total_scores) / len(total_scores) if total_scores else 0
        
        # Calculate Essay Progress (Grammar, Clarity, Arguments, Vocabulary)
        essay_progress = self.calculate_essay_progress(teacher_evals)
        
        # Calculate Monthly Essay Activities
        monthly_essay_activities = self.calculate_monthly_activities(teacher_evals)
        
        # Get recent essays
        recent_essays = student.essays.all()[:5]
        
        data = {
            'total_essays': total_essays,
            'total_assignments': total_assignments,
            'teacher_feedback_count': teacher_feedback_count,
                        'average_score': round(average_score, 2),
            'essay_progress': essay_progress,
            'monthly_essay_activities': monthly_essay_activities,
            'recent_essays': EssaySerializer(recent_essays, many=True).data
        }
        
        return Response(data)
    
    def calculate_essay_progress(self, evaluations):
        """Calculate average percentage for each category (Grammar, Clarity, Arguments, Vocabulary)"""
        if not evaluations.exists():
            return {
                'grammar': 0,
                'clarity': 0,
                'arguments': 0,
                'vocabulary': 0
            }
        
        # Use teacher scores if available, otherwise use AI scores
        total_grammar = total_clarity = total_arguments = total_vocabulary = 0
        eval_count = 0
        
        for eval in evaluations:
            # Prioritize teacher scores over AI scores
            grammar_score = eval.teacher_grammar_score if eval.teacher_grammar_score is not None else eval.grammar_score
            clarity_score = eval.teacher_clarity_score if eval.teacher_clarity_score is not None else eval.clarity_score
            arguments_score = eval.teacher_arguments_score if eval.teacher_arguments_score is not None else eval.arguments_score
            vocabulary_score = eval.teacher_vocabulary_score if eval.teacher_vocabulary_score is not None else eval.vocabulary_score
            
            if grammar_score is not None:
                total_grammar += grammar_score
                total_clarity += clarity_score or 0
                total_arguments += arguments_score or 0
                total_vocabulary += vocabulary_score or 0
                eval_count += 1
        
        if eval_count == 0:
            return {
                'grammar': 0,
                'clarity': 0,
                'arguments': 0,
                'vocabulary': 0
            }
        
        # Calculate percentages (out of max possible scores)
        grammar_percentage = round((total_grammar / (eval_count * 25)) * 100, 2)
        clarity_percentage = round((total_clarity / (eval_count * 25)) * 100, 2)
        arguments_percentage = round((total_arguments / (eval_count * 30)) * 100, 2)
        vocabulary_percentage = round((total_vocabulary / (eval_count * 20)) * 100, 2)
        
        return {
            'grammar': grammar_percentage,
            'clarity': clarity_percentage,
            'arguments': arguments_percentage,
            'vocabulary': vocabulary_percentage
        }
    
    def calculate_monthly_activities(self, evaluations):
        """Calculate monthly progress for each category"""
        monthly_data = defaultdict(lambda: {
            'grammar': {'total': 0, 'count': 0},
            'clarity': {'total': 0, 'count': 0},
            'arguments': {'total': 0, 'count': 0},
            'vocabulary': {'total': 0, 'count': 0}
        })
        
        months = [
            'January', 'February', 'March', 'April', 'May', 'June',
            'July', 'August', 'September', 'October', 'November', 'December'
        ]
        
        for eval in evaluations:
            # Get month name from evaluation date
            month = eval.created_at.strftime('%B')
            
            # Use teacher scores if available, otherwise use AI scores
            grammar_score = eval.teacher_grammar_score if eval.teacher_grammar_score is not None else eval.grammar_score
            clarity_score = eval.teacher_clarity_score if eval.teacher_clarity_score is not None else eval.clarity_score
            arguments_score = eval.teacher_arguments_score if eval.teacher_arguments_score is not None else eval.arguments_score
            vocabulary_score = eval.teacher_vocabulary_score if eval.teacher_vocabulary_score is not None else eval.vocabulary_score
            
            if grammar_score is not None:
                monthly_data[month]['grammar']['total'] += grammar_score
                monthly_data[month]['grammar']['count'] += 1
                
            if clarity_score is not None:
                monthly_data[month]['clarity']['total'] += clarity_score
                monthly_data[month]['clarity']['count'] += 1
                
            if arguments_score is not None:
                monthly_data[month]['arguments']['total'] += arguments_score
                monthly_data[month]['arguments']['count'] += 1
                
            if vocabulary_score is not None:
                monthly_data[month]['vocabulary']['total'] += vocabulary_score
                monthly_data[month]['vocabulary']['count'] += 1
        
        # Calculate percentages for each month
        result = {}
        for month in months:
            if month in monthly_data and any(monthly_data[month][cat]['count'] > 0 for cat in ['grammar', 'clarity', 'arguments', 'vocabulary']):
                result[month] = {
                    'grammar': round((monthly_data[month]['grammar']['total'] / (monthly_data[month]['grammar']['count'] * 25)) * 100, 2) if monthly_data[month]['grammar']['count'] > 0 else 0,
                    'clarity': round((monthly_data[month]['clarity']['total'] / (monthly_data[month]['clarity']['count'] * 25)) * 100, 2) if monthly_data[month]['clarity']['count'] > 0 else 0,
                    'arguments': round((monthly_data[month]['arguments']['total'] / (monthly_data[month]['arguments']['count'] * 30)) * 100, 2) if monthly_data[month]['arguments']['count'] > 0 else 0,
                    'vocabulary': round((monthly_data[month]['vocabulary']['total'] / (monthly_data[month]['vocabulary']['count'] * 20)) * 100, 2) if monthly_data[month]['vocabulary']['count'] > 0 else 0,
                }
            else:
                # Only include months with data
                continue
        
        return result

class EssayListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsStudentPermission]
    
    def get_serializer_class(self):
        if self.request.method == 'POST':
            return EssayCreateSerializer
        return EssaySerializer
    
    def get_queryset(self):
        return Essay.objects.filter(student=self.request.user)
    
    def perform_create(self, serializer):
        from .ai_service import auto_evaluate_essay, detect_essay_type, generate_inline_suggestions
        
        # Save essay with student
        essay = serializer.save(student=self.request.user)
        
        # Initialize updated_text with the original essay text
        essay.updated_text = essay.essay_text
        
        # Auto-detect essay type using AI
        try:
            if essay.file_upload:
                detected_type = detect_essay_type(essay.essay_text)
                essay.essay_type = detected_type
                essay.save()
        except Exception as e:
            # Default to 'expository' if detection fails
            essay.essay_type = 'expository'
            essay.save()
        
        # Generate inline suggestions
        try:
            suggestions_result = generate_inline_suggestions(
                content=essay.essay_text,
                essay_type=essay.essay_type or 'expository',
                suggestion_level=essay.suggestion_level
            )
            essay.suggestions = suggestions_result.get('suggestions', [])
            essay.save()
        except Exception as e:
            print(f"Failed to generate suggestions for essay {essay.id}: {str(e)}")
        
        # Auto-evaluate the essay using AI
        try:
            auto_evaluate_essay(essay)
        except Exception as e:
            # If AI evaluation fails, create a basic evaluation to prevent errors
            from .models import Evaluation
            Evaluation.objects.get_or_create(
                essay=essay,
                defaults={
                    'grammar_score': 0,
                    'clarity_score': 0,
                    'arguments_score': 0,
                    'vocabulary_score': 0,
                    'suggestions': f"AI evaluation failed: {str(e)}",
                    'overall_feedback': "Please try manual evaluation or contact support",
                    'is_ai_evaluation': True
                }
            )

class EssayInlineSuggestionsView(APIView):
    """
    Generate Grammarly-like inline suggestions for an essay
    """
    permission_classes = [IsStudentPermission]
    
    def get(self, request, pk):
        try:
            essay = get_object_or_404(Essay, pk=pk, student=request.user)
            
            # Get the current essay content (use updated_text if available, otherwise original)
            current_text = essay.updated_text or essay.essay_text
            if not current_text:
                return Response(
                    {'error': 'No content available for this essay'}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Check if we already have valid suggestions for the current text
            existing_suggestions = essay.suggestions or []
            regenerate = request.query_params.get('regenerate', 'false').lower() == 'true'
            
            if existing_suggestions and not regenerate:
                # Return existing suggestions with comprehensive data
                suggestion_categories = {}
                for suggestion in existing_suggestions:
                    category = suggestion.get('category', 'other')
                    suggestion_categories[category] = suggestion_categories.get(category, 0) + 1
                
                return Response({
                    'success': True,
                    'essay_id': essay.id,
                    'essay_title': essay.title,
                    'essay_type': essay.essay_type,
                    'original_text': essay.essay_text,
                    'updated_text': current_text,
                    'content_length': len(current_text),
                    'text_stats': {
                        'word_count': len(current_text.split()),
                        'character_count': len(current_text),
                        'paragraph_count': current_text.count('\n\n') + 1,
                        'sentence_count': current_text.count('.') + current_text.count('!') + current_text.count('?')
                    },
                    'suggestions': existing_suggestions,
                    'total_suggestions': len(existing_suggestions),
                    'suggestion_summary': {
                        'categories': suggestion_categories,
                        'high_priority': len([s for s in existing_suggestions if s.get('confidence') == 'high']),
                        'medium_priority': len([s for s in existing_suggestions if s.get('confidence') == 'medium']),
                        'low_priority': len([s for s in existing_suggestions if s.get('confidence') == 'low'])
                    },
                    'overall_quality_score': 75,  # Default score
                    'suggestion_level': essay.suggestion_level,
                    'available_levels': ['Low - Conservative suggestions', 'Medium - Balanced suggestions', 'High - Aggressive suggestions'],
                    'essay_status': essay.status,
                    'last_updated': essay.updated_at.isoformat() if essay.updated_at else None,
                    'cached': True,
                    'api_info': {
                        'version': '1.0',
                        'endpoints': {
                            'accept': f'/api/students/essays/{essay.id}/suggestions/accept/',
                            'reject': f'/api/students/essays/{essay.id}/suggestions/reject/',
                            'bulk_action': f'/api/students/essays/{essay.id}/suggestions/bulk-action/'
                        }
                    }
                })
            
            # Get suggestion level from query params or essay settings
            suggestion_level = request.query_params.get('suggestion_level', essay.suggestion_level)
            
            # Generate new inline suggestions based on current text
            from .ai_service import generate_inline_suggestions
            suggestions_result = generate_inline_suggestions(
                content=current_text,
                essay_type=essay.essay_type or 'expository',
                suggestion_level=suggestion_level
            )
            
            # Save suggestions to database for future reference
            new_suggestions = suggestions_result.get('suggestions', [])
            essay.suggestions = new_suggestions
            essay.save()
            
            # Calculate suggestion statistics for frontend
            suggestion_categories = {}
            for suggestion in new_suggestions:
                category = suggestion.get('category', 'other')
                suggestion_categories[category] = suggestion_categories.get(category, 0) + 1
            
            return Response({
                'success': True,
                'essay_id': essay.id,
                'essay_title': essay.title,
                'essay_type': essay.essay_type,
                'original_text': essay.essay_text,
                'updated_text': current_text,
                'content_length': len(current_text),
                'text_stats': {
                    'word_count': len(current_text.split()),
                    'character_count': len(current_text),
                    'paragraph_count': current_text.count('\n\n') + 1,
                    'sentence_count': current_text.count('.') + current_text.count('!') + current_text.count('?')
                },
                'suggestions': new_suggestions,
                'total_suggestions': len(new_suggestions),
                'suggestion_summary': {
                    'categories': suggestion_categories,
                    'high_priority': len([s for s in new_suggestions if s.get('confidence') == 'high']),
                    'medium_priority': len([s for s in new_suggestions if s.get('confidence') == 'medium']),
                    'low_priority': len([s for s in new_suggestions if s.get('confidence') == 'low'])
                },
                'overall_quality_score': suggestions_result.get('overall_quality_score', 75),
                'suggestion_level': suggestion_level,
                'available_levels': ['Low - Conservative suggestions', 'Medium - Balanced suggestions', 'High - Aggressive suggestions'],
                'essay_status': essay.status,
                'last_updated': essay.updated_at.isoformat() if essay.updated_at else None,
                'cached': False,
                'api_info': {
                    'version': '1.0',
                    'endpoints': {
                        'accept': f'/api/students/essays/{essay.id}/suggestions/accept/',
                        'reject': f'/api/students/essays/{essay.id}/suggestions/reject/',
                        'bulk_action': f'/api/students/essays/{essay.id}/suggestions/bulk-action/'
                    }
                },
                'error': suggestions_result.get('error')
            })
            
        except Exception as e:
            return Response(
                {'error': f'Failed to generate suggestions: {str(e)}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class EssaySuggestionAcceptView(APIView):
    """Accept a specific suggestion and apply it to the essay"""
    permission_classes = [IsStudentPermission]

    def post(self, request, pk):
        try:
            # Get the essay
            essay = get_object_or_404(Essay, pk=pk, student=request.user)
            suggestion_id = request.data.get('suggestion_id')
            
            if not suggestion_id:
                return Response({
                    'success': False,
                    'error': 'suggestion_id is required',
                    'code': 'MISSING_SUGGESTION_ID'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Find the suggestion
            current_suggestions = essay.suggestions or []
            suggestion_found = None
            
            for sug in current_suggestions:
                if sug.get('id') == suggestion_id:
                    suggestion_found = sug
                    break
            
            if not suggestion_found:
                return Response({
                    'success': False,
                    'error': f'Suggestion with ID "{suggestion_id}" not found',
                    'code': 'SUGGESTION_NOT_FOUND',
                    'available_suggestion_ids': [s.get('id') for s in current_suggestions]
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Apply the suggestion using the model method
            success, message = essay.apply_suggestion(suggestion_id, current_suggestions)
            
            if not success:
                return Response({
                    'success': False,
                    'error': message,
                    'code': 'SUGGESTION_APPLY_FAILED'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Return comprehensive response
            remaining_suggestions = essay.suggestions or []
            
            # Calculate remaining categories
            remaining_categories = {}
            for suggestion in remaining_suggestions:
                category = suggestion.get('category', 'other')
                remaining_categories[category] = remaining_categories.get(category, 0) + 1
            
            return Response({
                'success': True,
                'message': 'Suggestion accepted and applied successfully',
                'essay_id': essay.id,
                'suggestion_applied': {
                    'id': suggestion_found['id'],
                    'type': suggestion_found.get('type'),
                    'original_text': suggestion_found.get('original_text'),
                    'suggested_text': suggestion_found.get('suggested_text'),
                    'category': suggestion_found.get('category'),
                    'explanation': suggestion_found.get('explanation')
                },
                'updated_text': essay.updated_text,
                'text_stats': {
                    'word_count': len(essay.updated_text.split()),
                    'character_count': len(essay.updated_text),
                    'paragraph_count': essay.updated_text.count('\n\n') + 1,
                    'sentence_count': essay.updated_text.count('.') + essay.updated_text.count('!') + essay.updated_text.count('?')
                },
                'suggestion_action': {
                    'action_type': 'accept',
                    'suggestion_id': suggestion_id,
                    'applied_change': {
                        'original': suggestion_found.get('original_text'),
                        'replacement': suggestion_found.get('suggested_text'),
                        'explanation': suggestion_found.get('explanation'),
                        'position': f"{suggestion_found.get('start_position')}-{suggestion_found.get('end_position')}",
                        'position_shift': 0,
                        'category': suggestion_found.get('category'),
                        'confidence': suggestion_found.get('confidence')
                    }
                },
                'remaining_suggestions': len(remaining_suggestions),
                'remaining_categories': remaining_categories,
                'text_changes': {
                    'character_difference': len(suggestion_found.get('suggested_text', '')) - len(suggestion_found.get('original_text', '')),
                    'word_difference': len(suggestion_found.get('suggested_text', '').split()) - len(suggestion_found.get('original_text', '').split())
                },
                'next_actions': {
                    'can_continue': len(remaining_suggestions) > 0,
                    'can_regenerate': True,
                    'recommended_action': 'continue' if remaining_suggestions else 'complete'
                },
                'api_info': {
                    'timestamp': datetime.now().isoformat(),
                    'endpoints': {
                        'get_suggestions': f'/api/students/essays/{essay.id}/suggestions/',
                        'reject': f'/api/students/essays/{essay.id}/suggestions/reject/',
                        'bulk_action': f'/api/students/essays/{essay.id}/suggestions/bulk-action/'
                    }
                }
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response({
                'success': False,
                'error': f'Internal server error: {str(e)}',
                'code': 'INTERNAL_ERROR'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class EssaySuggestionRejectView(APIView):
    """Reject a specific suggestion without applying it"""
    permission_classes = [IsStudentPermission]

    def post(self, request, pk):
        try:
            essay = get_object_or_404(Essay, pk=pk, student=request.user)
            suggestion_id = request.data.get('suggestion_id')
            
            if not suggestion_id:
                return Response({
                    'success': False,
                    'error': 'suggestion_id is required',
                    'code': 'MISSING_SUGGESTION_ID'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Find and remove the suggestion
            current_suggestions = essay.suggestions or []
            suggestion_found = None
            
            for sug in current_suggestions:
                if sug.get('id') == suggestion_id:
                    suggestion_found = sug
                    break
            
            if not suggestion_found:
                return Response({
                    'success': False,
                    'error': f'Suggestion with ID "{suggestion_id}" not found',
                    'code': 'SUGGESTION_NOT_FOUND',
                    'available_suggestion_ids': [s.get('id') for s in current_suggestions]
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Remove the suggestion
            was_removed = essay.remove_suggestion(suggestion_id)
            
            if not was_removed:
                return Response({
                    'success': False,
                    'error': 'Failed to remove suggestion',
                    'code': 'REMOVE_FAILED'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            remaining_suggestions = essay.suggestions or []
            
            # Calculate remaining categories
            remaining_categories = {}
            for suggestion in remaining_suggestions:
                category = suggestion.get('category', 'other')
                remaining_categories[category] = remaining_categories.get(category, 0) + 1
            
            return Response({
                'success': True,
                'message': 'Suggestion rejected successfully',
                'essay_id': essay.id,
                'suggestion_action': {
                    'action_type': 'reject',
                    'suggestion_id': suggestion_id,
                    'rejected_suggestion': {
                        'original': suggestion_found.get('original_text'),
                        'suggestion': suggestion_found.get('suggested_text'),
                        'explanation': suggestion_found.get('explanation'),
                        'category': suggestion_found.get('category'),
                        'confidence': suggestion_found.get('confidence'),
                        'position': f"{suggestion_found.get('start_position')}-{suggestion_found.get('end_position')}"
                    }
                },
                'remaining_suggestions': len(remaining_suggestions),
                'remaining_categories': remaining_categories,
                'text_unchanged': True,
                'current_text': essay.updated_text or essay.essay_text,
                'next_actions': {
                    'can_continue': len(remaining_suggestions) > 0,
                    'can_regenerate': True,
                    'recommended_action': 'continue' if remaining_suggestions else 'complete'
                },
                'api_info': {
                    'timestamp': datetime.now().isoformat(),
                    'endpoints': {
                        'get_suggestions': f'/api/students/essays/{essay.id}/suggestions/',
                        'accept': f'/api/students/essays/{essay.id}/suggestions/accept/',
                        'bulk_action': f'/api/students/essays/{essay.id}/suggestions/bulk-action/'
                    }
                }
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response({
                'success': False,
                'error': f'Internal server error: {str(e)}',
                'code': 'INTERNAL_ERROR'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class EssaySuggestionBulkActionView(APIView):
    """Bulk accept or reject multiple suggestions"""
    permission_classes = [IsStudentPermission]

    def post(self, request, pk):
        try:
            essay = get_object_or_404(Essay, pk=pk, student=request.user)
            action = request.data.get('action')
            suggestion_ids = request.data.get('suggestion_ids', [])
            
            if action not in ['accept', 'reject', 'accept_all', 'reject_all']:
                return Response({
                    'success': False,
                    'error': 'Invalid action. Must be: accept, reject, accept_all, or reject_all',
                    'code': 'INVALID_ACTION'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            current_suggestions = essay.suggestions or []
            
            if action in ['accept_all', 'reject_all']:
                target_suggestions = current_suggestions.copy()
            else:
                if not suggestion_ids:
                    return Response({
                        'success': False,
                        'error': 'suggestion_ids required for specific accept/reject actions',
                        'code': 'MISSING_SUGGESTION_IDS'
                    }, status=status.HTTP_400_BAD_REQUEST)
                
                target_suggestions = [s for s in current_suggestions if s.get('id') in suggestion_ids]
                
                if len(target_suggestions) != len(suggestion_ids):
                    found_ids = [s.get('id') for s in target_suggestions]
                    missing_ids = [sid for sid in suggestion_ids if sid not in found_ids]
                    return Response({
                        'success': False,
                        'error': f'Some suggestion IDs not found: {missing_ids}',
                        'code': 'SUGGESTIONS_NOT_FOUND',
                        'missing_ids': missing_ids
                    }, status=status.HTTP_404_NOT_FOUND)
            
            processed_count = 0
            failed_count = 0
            errors = []
            applied_changes = []
            
            if action in ['accept', 'accept_all']:
                # Process suggestions in reverse order by position to avoid position shifts
                target_suggestions.sort(key=lambda x: x.get('start_position', 0), reverse=True)
                
                for suggestion in target_suggestions:
                    success, message = essay.apply_suggestion(suggestion['id'], essay.suggestions)
                    if success:
                        processed_count += 1
                        applied_changes.append({
                            'id': suggestion['id'],
                            'original': suggestion.get('original_text'),
                            'replacement': suggestion.get('suggested_text'),
                            'position': f"{suggestion.get('start_position')}-{suggestion.get('end_position')}"
                        })
                    else:
                        failed_count += 1
                        errors.append(f"Failed to apply {suggestion['id']}: {message}")
            
            elif action in ['reject', 'reject_all']:
                for suggestion in target_suggestions:
                    if essay.remove_suggestion(suggestion['id']):
                        processed_count += 1
                    else:
                        failed_count += 1
                        errors.append(f"Failed to remove {suggestion['id']}")
            
            remaining_suggestions = essay.suggestions or []
            action_word = 'accepted' if action in ['accept', 'accept_all'] else 'rejected'
            
            # Calculate remaining categories
            remaining_categories = {}
            for suggestion in remaining_suggestions:
                category = suggestion.get('category', 'other')
                remaining_categories[category] = remaining_categories.get(category, 0) + 1
            
            response_data = {
                'success': True,
                'message': f'Bulk action completed: {processed_count} suggestions {action_word}',
                'essay_id': essay.id,
                'action_type': action,
                'processed_count': processed_count,
                'failed_count': failed_count,
                'updated_text': essay.updated_text or essay.essay_text,
                'text_stats': {
                    'word_count': len((essay.updated_text or essay.essay_text).split()),
                    'character_count': len(essay.updated_text or essay.essay_text),
                    'paragraph_count': (essay.updated_text or essay.essay_text).count('\n\n') + 1,
                    'sentence_count': (essay.updated_text or essay.essay_text).count('.') + (essay.updated_text or essay.essay_text).count('!') + (essay.updated_text or essay.essay_text).count('?')
                },
                'bulk_results': {
                    'requested_suggestions': len(target_suggestions),
                    'applied_changes': applied_changes,
                    'failed_changes': [],
                    'success_count': processed_count,
                    'failure_count': failed_count,
                    'success_rate': (processed_count / len(target_suggestions) * 100) if target_suggestions else 100
                },
                'remaining_suggestions': len(remaining_suggestions),
                'remaining_categories': remaining_categories,
                'text_changes': {
                    'total_character_change': 0,  # Calculate if needed
                    'total_word_change': 0
                },
                'next_actions': {
                    'can_continue': len(remaining_suggestions) > 0,
                    'can_regenerate': True,
                    'recommended_action': 'continue' if remaining_suggestions else 'complete'
                },
                'api_info': {
                    'timestamp': datetime.now().isoformat(),
                    'endpoints': {
                        'get_suggestions': f'/api/students/essays/{essay.id}/suggestions/',
                        'accept': f'/api/students/essays/{essay.id}/suggestions/accept/',
                        'reject': f'/api/students/essays/{essay.id}/suggestions/reject/'
                    }
                }
            }
            
            if errors:
                response_data['warnings'] = errors
            
            return Response(response_data, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response({
                'success': False,
                'error': f'Internal server error: {str(e)}',
                'code': 'INTERNAL_ERROR'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class EssayDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = EssaySerializer
    
    def get_queryset(self):
        return Essay.objects.filter(student=self.request.user)
    
    def retrieve(self, request, *args, **kwargs):
        essay = self.get_object()
        serializer = self.get_serializer(essay)
        data = serializer.data
        
        # For students, return updated_text and suggestions
        current_text = essay.updated_text or essay.essay_text
        data['updated_text'] = current_text
        data['suggestions'] = essay.suggestions or []
        data['total_suggestions'] = len(essay.suggestions) if essay.suggestions else 0
        
        # Add comprehensive inline suggestions data if they exist
        if essay.suggestions:
            suggestion_categories = {}
            for suggestion in essay.suggestions:
                category = suggestion.get('category', 'other')
                suggestion_categories[category] = suggestion_categories.get(category, 0) + 1
            
            data['text_stats'] = {
                'word_count': len(current_text.split()),
                'character_count': len(current_text),
                'paragraph_count': current_text.count('\n\n') + 1,
                'sentence_count': current_text.count('.') + current_text.count('!') + current_text.count('?')
            }
            
            data['suggestion_summary'] = {
                'categories': suggestion_categories,
                'high_priority': len([s for s in essay.suggestions if s.get('confidence') == 'high']),
                'medium_priority': len([s for s in essay.suggestions if s.get('confidence') == 'medium']),
                'low_priority': len([s for s in essay.suggestions if s.get('confidence') == 'low'])
            }
            
            data['api_info'] = {
                'version': '1.0',
                'endpoints': {
                    'suggestions': f'/api/students/essays/{essay.id}/suggestions/',
                    'accept': f'/api/students/essays/{essay.id}/suggestions/accept/',
                    'reject': f'/api/students/essays/{essay.id}/suggestions/reject/',
                    'bulk_action': f'/api/students/essays/{essay.id}/suggestions/bulk-action/'
                }
            }
        
        return Response(data)
    
    def update(self, request, *args, **kwargs):
        # Prevent file upload updates
        if 'file_upload' in request.data:
            return Response(
                {'error': 'File upload cannot be updated. You can only update title, suggestion_level, and coaching_level.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().update(request, *args, **kwargs)

class AssignmentListView(generics.ListAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = AssignmentSerializer
    
    def get_queryset(self):
        student = self.request.user
        # Get assignments from teachers assigned to this student
        teacher_relations = TeacherStudentRelation.objects.filter(
            student=student, status='accepted'
        )
        teacher_ids = teacher_relations.values_list('teacher_id', flat=True)
        return Assignment.objects.filter(teacher_id__in=teacher_ids)

class AssignmentSubmissionCreateView(generics.CreateAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = AssignmentSubmissionCreateSerializer
    
    def perform_create(self, serializer):
        assignment_id = self.kwargs['assignment_id']
        assignment = get_object_or_404(Assignment, id=assignment_id)
        
        submission = serializer.save(
            student=self.request.user,
            assignment=assignment
        )
        
        # Try to automatically evaluate the assignment submission using AI
        try:
            from .ai_service import auto_evaluate_assignment
            auto_evaluate_assignment(submission)
        except Exception as e:
            # If AI evaluation fails, log the error but don't fail the submission
            print(f"AI evaluation failed for assignment submission {submission.id}: {str(e)}")
            # Set default AI scores so the submission still works
            submission.ai_grammar_score = 0
            submission.ai_clarity_score = 0
            submission.ai_arguments_score = 0
            submission.ai_vocabulary_score = 0
            submission.ai_total_score = 0
            submission.ai_feedback = "AI evaluation temporarily unavailable"
            submission.ai_suggestions = "AI evaluation will be completed later"
            submission.is_ai_evaluated = False
            submission.save()
        
        # Create an Evaluation record for consistency
        try:
            from .models import Evaluation
            Evaluation.objects.get_or_create(
                assignment_submission=submission,
                defaults={
                    'grammar_score': submission.ai_grammar_score,
                    'clarity_score': submission.ai_clarity_score,
                    'arguments_score': submission.ai_arguments_score,
                    'vocabulary_score': submission.ai_vocabulary_score,
                    'suggestions': submission.ai_suggestions,
                    'overall_feedback': submission.ai_feedback,
                    'is_ai_evaluation': True
                }
            )
        except Exception as e:
            # Fallback evaluation if creation fails
            print(f"Evaluation creation failed for assignment submission {submission.id}: {str(e)}")
            try:
                from .models import Evaluation
                Evaluation.objects.get_or_create(
                    assignment_submission=submission,
                    defaults={
                        'grammar_score': 0,
                        'clarity_score': 0,
                        'arguments_score': 0,
                        'vocabulary_score': 0,
                        'suggestions': "Evaluation temporarily unavailable",
                        'overall_feedback': "Please contact support",
                        'is_ai_evaluation': True
                    }
                )
            except Exception as final_e:
                print(f"Final fallback evaluation failed: {str(final_e)}")
                # At this point, just let the submission succeed without evaluation

class AssignmentSubmissionDetailView(generics.RetrieveAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = AssignmentSubmissionSerializer
    
    def get_queryset(self):
        return AssignmentSubmission.objects.filter(student=self.request.user)

class MyTeachersView(generics.ListAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = TeacherStudentRelationSerializer
    
    def get_queryset(self):
        return TeacherStudentRelation.objects.filter(
            student=self.request.user,
            status='accepted'
        )

class TeacherRequestResponseView(APIView):
    permission_classes = [IsStudentPermission]
    
    def post(self, request, relation_id):
        relation = get_object_or_404(
            TeacherStudentRelation, 
            id=relation_id, 
            student=request.user,
            status='pending'
        )
        
        action = request.data.get('action')
        if action == 'accept':
            relation.status = 'accepted'
            relation.save()
            return Response({'message': 'Teacher request accepted'})
        elif action == 'reject':
            relation.delete()
            return Response({'message': 'Teacher request rejected'})
        
        return Response(
            {'error': 'Invalid action'}, 
            status=status.HTTP_400_BAD_REQUEST
        )

class AcceptAllTeacherRequestsView(APIView):
    permission_classes = [IsStudentPermission]
    
    def post(self, request):
        pending_relations = TeacherStudentRelation.objects.filter(
            student=request.user,
            status='pending'
        )
        
        count = pending_relations.update(status='accepted')
        return Response({'message': f'{count} teacher requests accepted'})

# Additional Essay APIs
class RecentEssaysView(generics.ListAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = EssaySerializer
    
    def get_queryset(self):
        return Essay.objects.filter(student=self.request.user).order_by('-submitted_at')[:10]

class EssayCompareUploadView(APIView):
    permission_classes = [IsStudentPermission]
    
    @method_decorator(csrf_exempt, name='dispatch')
    def post(self, request):
        try:
            if 'essay1' not in request.FILES or 'essay2' not in request.FILES:
                return JsonResponse({'error': 'Please upload both essay files'}, status=400)

            file1 = request.FILES['essay1']
            file2 = request.FILES['essay2']

            if not (file1.name.lower().endswith(('.txt', '.docx', '.pdf')) and 
                    file2.name.lower().endswith(('.txt', '.docx', '.pdf'))):
                return JsonResponse({'error': 'Both files must be TXT, DOCX, or PDF format'}, status=400)

            lines1 = doc_processor.extract_lines(file1)
            lines2 = doc_processor.extract_lines(file2)

            full_essay1 = "\n".join(lines1)
            full_essay2 = "\n".join(lines2)
            
            # Try to use AI for analysis if available
            try:
                from .ai_service import get_openai_client, get_openai_model
                client = get_openai_client()
                model = get_openai_model()
                
                if not client or not model:
                    raise Exception("AI service not available")
                
                analysis_prompt1 = f"""
                Analyze this essay and provide a brief summary of its characteristics (tone, style, structure, main ideas) in 2-3 sentences:
                
                {full_essay1[:1000]}...
                """
                
                analysis_prompt2 = f"""
                Analyze this essay and provide a brief summary of its characteristics (tone, style, structure, main ideas) in 2-3 sentences:
                
                {full_essay2[:1000]}...
                """
                
                try:
                    response1 = client.chat.completions.create(
                        model=model,
                        messages=[{"role": "user", "content": analysis_prompt1}]
                    )
                    essay1_analysis = response1.choices[0].message.content.strip()
                except Exception as e:
                    essay1_analysis = f"Error analyzing first essay: {str(e)}"
                    
                try:
                    response2 = client.chat.completions.create(
                        model=model,
                        messages=[{"role": "user", "content": analysis_prompt2}]
                    )
                    essay2_analysis = response2.choices[0].message.content.strip()
                except Exception as e:
                    essay2_analysis = f"Error analyzing second essay: {str(e)}"

                summary_prompt = f"""
                Compare these two essays and identify key differences in tone, structure, ideas, and writing style.
                Provide 3-5 bullet points highlighting the main differences:

                Essay 1: {full_essay1[:500]}...
                Essay 2: {full_essay2[:500]}...
                """

                try:
                    summary_response = client.chat.completions.create(
                        model=model,
                        messages=[{"role": "user", "content": summary_prompt}]
                    )
                    key_differences = summary_response.choices[0].message.content.strip()
                except Exception as e:
                    key_differences = f"Error generating comparison: {str(e)}"

                return JsonResponse({
                    'status': 'success',
                    'draft1_analysis': essay1_analysis,
                    'draft2_analysis': essay2_analysis,
                    'key_differences': key_differences,
                    'file1_name': file1.name,
                    'file2_name': file2.name,
                    'content1_length': len(full_essay1),
                    'content2_length': len(full_essay2),
                    'timestamp': datetime.now().isoformat()
                }, status=200)
                
            except Exception as e:
                # Fallback to basic comparison without AI
                basic_comparison = {
                    'status': 'success',
                    'draft1_analysis': f'Essay 1 contains {len(full_essay1)} characters and {len(lines1)} lines.',
                    'draft2_analysis': f'Essay 2 contains {len(full_essay2)} characters and {len(lines2)} lines.',
                    'key_differences': 'AI analysis unavailable. Basic comparison: Essay lengths and structure differ.',
                    'file1_name': file1.name,
                    'file2_name': file2.name,
                    'content1_length': len(full_essay1),
                    'content2_length': len(full_essay2),
                    'timestamp': datetime.now().isoformat(),
                    'note': f'AI analysis failed: {str(e)}'
                }
                return JsonResponse(basic_comparison, status=200)

        except Exception as e:
            print(f"Error in essay comparison: {e}")
            return JsonResponse({'error': f'Essay comparison failed: {str(e)}'}, status=500)

# Additional Assignment APIs
class StudentAssignmentSubmissionsView(generics.ListAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = AssignmentSubmissionSerializer
    
    def get_queryset(self):
        queryset = AssignmentSubmission.objects.filter(student=self.request.user)
        
        # Filter by status if provided
        status_filter = self.request.query_params.get('status', None)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        
        return queryset.order_by('-submitted_at')

class AssignmentSubmissionUpdateView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = AssignmentSubmissionSerializer
    
    def get_queryset(self):
        return AssignmentSubmission.objects.filter(student=self.request.user)

# Evaluation APIs
class StudentEvaluationsView(generics.ListAPIView):
    permission_classes = [IsStudentPermission]
    serializer_class = EvaluationSerializer
    
    def get_queryset(self):
        return Evaluation.objects.filter(
            Q(essay__student=self.request.user) | 
            Q(assignment_submission__student=self.request.user)
        )

class EvaluationDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = EvaluationSerializer
    
    def get_queryset(self):
        user = self.request.user
        if user.role == 'student':
            return Evaluation.objects.filter(
                Q(essay__student=user) | Q(assignment_submission__student=user)
            )
        elif user.role == 'teacher':
            # Get evaluations for teacher's assigned students or created assignments
            student_relations = TeacherStudentRelation.objects.filter(
                teacher=user, status='accepted'
            )
            student_ids = student_relations.values_list('student_id', flat=True)
            return Evaluation.objects.filter(
                Q(essay__student_id__in=student_ids) | 
                Q(assignment_submission__assignment__teacher=user)
            )
        return Evaluation.objects.none()

# Teacher-Student Relation APIs
class TeacherStudentRelationListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TeacherStudentRelationSerializer
    
    def get_queryset(self):
        user = self.request.user
        if user.role == 'student':
            return TeacherStudentRelation.objects.filter(student=user)
        elif user.role == 'teacher':
            return TeacherStudentRelation.objects.filter(teacher=user)
        return TeacherStudentRelation.objects.none()

class TeacherStudentRelationCreateView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TeacherStudentRelationSerializer
    
    def perform_create(self, serializer):
        user = self.request.user
        if user.role == 'teacher':
            # Teacher creating relation with student
            student_email = self.request.data.get('student_email')
            try:
                student = User.objects.get(email=student_email, role='student')
                serializer.save(teacher=user, student=student)
            except User.DoesNotExist:
                raise serializers.ValidationError("Student not found")
        else:
            # Student creating relation with teacher
            teacher_email = self.request.data.get('teacher_email')
            try:
                teacher = User.objects.get(email=teacher_email, role='teacher')
                serializer.save(teacher=teacher, student=user)
            except User.DoesNotExist:
                raise serializers.ValidationError("Teacher not found")

class TeacherStudentRelationUpdateView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TeacherStudentRelationSerializer
    
    def get_queryset(self):
        user = self.request.user
        if user.role == 'student':
            return TeacherStudentRelation.objects.filter(student=user)
        elif user.role == 'teacher':
            return TeacherStudentRelation.objects.filter(teacher=user)
        return TeacherStudentRelation.objects.none()
