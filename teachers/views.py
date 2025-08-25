from rest_framework import generics, status, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Q, Sum, Case, When, IntegerField
from django.shortcuts import get_object_or_404
from django.utils import timezone
from datetime import datetime, timedelta
import calendar
from students.models import Essay, Assignment, AssignmentSubmission, Evaluation, TeacherStudentRelation
from .serializers import (
    AssignmentCreateSerializer, AssignmentDetailSerializer,
    StudentEssaySerializer, StudentSubmissionSerializer,
    TeacherEvaluationSerializer, MyStudentSerializer,
    TeacherDashboardSerializer, TeacherAnalyticsSerializer,
    StudentRequestSerializer, TeacherStudentRelationSerializer
)

User = get_user_model()

class IsTeacherPermission(permissions.BasePermission):
    """Permission to check if user is a teacher"""
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == 'teacher'

class TeacherDashboardView(APIView):
    permission_classes = [IsTeacherPermission]
    
    def get(self, request):
        teacher = request.user
        
        # Get assigned students
        student_ids = TeacherStudentRelation.objects.filter(
            teacher=teacher, status='accepted'
        ).values_list('student_id', flat=True)
        
        # Total students assigned to teacher
        total_students = len(student_ids)
        
        # Get all essays and assignment submissions by assigned students
        essays = Essay.objects.filter(student_id__in=student_ids)
        submissions = AssignmentSubmission.objects.filter(
            student_id__in=student_ids,
            assignment__teacher=teacher
        )
        total_essays_submitted = submissions.count()
        
        # Only count evaluations by this teacher
        reviewed_essays_count = Evaluation.objects.filter(
            essay__in=essays,
            evaluated_by_teacher=teacher
        ).count()
        
        reviewed_submissions_count = Evaluation.objects.filter(
            assignment_submission__in=submissions,
            evaluated_by_teacher=teacher
        ).count()
        
        total_reviewed = reviewed_submissions_count
        
        # Pending reviews = total submitted - total reviewed by this teacher
        pending_reviews = total_essays_submitted - total_reviewed
        
        # Average score from this teacher's evaluations only
        teacher_evals = Evaluation.objects.filter(
            assignment_submission__student_id__in=student_ids, 
            evaluated_by_teacher=teacher,
            teacher_grammar_score__isnull=False,
            teacher_clarity_score__isnull=False,
            teacher_arguments_score__isnull=False,
            teacher_vocabulary_score__isnull=False
        )
        scores = [e.total_teacher_score for e in teacher_evals if e.total_teacher_score is not None]
        avg_score = round(sum(scores) / len(scores), 2) if scores else 0
        
        # Get recent student essays
        recent_essays = essays.order_by('-submitted_at')[:5]
        
        data = {
            'total_students': total_students,
            'total_essays_submitted': total_essays_submitted,
            'pending_reviews': pending_reviews,
            'average_score': avg_score,
            'recent_student_essays': StudentEssaySerializer(recent_essays, many=True).data
        }
        
        return Response(data)

class AssignmentListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsTeacherPermission]
    
    def get_queryset(self):
        return Assignment.objects.filter(teacher=self.request.user)
    
    def get_serializer_class(self):
        if self.request.method == 'POST':
            return AssignmentCreateSerializer
        return AssignmentDetailSerializer
    
    def perform_create(self, serializer):
        serializer.save(teacher=self.request.user)

class AssignmentDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsTeacherPermission]
    serializer_class = AssignmentDetailSerializer
    
    def get_queryset(self):
        return Assignment.objects.filter(teacher=self.request.user)

class StudentEssaysView(generics.ListAPIView):
    permission_classes = [IsTeacherPermission]
    serializer_class = StudentEssaySerializer
    
    def get_queryset(self):
        teacher = self.request.user
        # Get essays from assigned students only
        student_relations = TeacherStudentRelation.objects.filter(
            teacher=teacher, status='accepted'
        )
        student_ids = student_relations.values_list('student_id', flat=True)
        return Essay.objects.filter(student_id__in=student_ids)

class StudentSubmissionsView(generics.ListAPIView):
    permission_classes = [IsTeacherPermission]
    serializer_class = StudentSubmissionSerializer
    
    def get_queryset(self):
        teacher = self.request.user
        queryset = AssignmentSubmission.objects.filter(assignment__teacher=teacher)
        
        # Filter by status if provided
        status_filter = self.request.query_params.get('status', None)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        
        return queryset.order_by('-submitted_at')

class EvaluateEssayView(APIView):
    permission_classes = [IsTeacherPermission]
    
    def post(self, request, essay_id):
        essay = get_object_or_404(Essay, id=essay_id)
        teacher = request.user
        
        # Check if teacher has access to this essay (student is assigned)
        if not TeacherStudentRelation.objects.filter(
            teacher=teacher,
            student=essay.student,
            status='accepted'
        ).exists():
            return Response(
                {'error': 'You do not have permission to evaluate this essay'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Create or update evaluation for this specific teacher
        evaluation, created = Evaluation.objects.get_or_create(
            essay=essay,
            evaluated_by=teacher,
            defaults={'is_ai_evaluation': False}
        )
        
        serializer = TeacherEvaluationSerializer(evaluation, data=request.data, partial=True)
        
        if serializer.is_valid():
            serializer.save()
            
            # Update essay status to reviewed if this is the first teacher evaluation
            if created:
                essay.status = 'reviewed'
                essay.save()
                
            return Response(serializer.data)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class EvaluateSubmissionView(APIView):
    permission_classes = [IsTeacherPermission]
    
    def post(self, request, submission_id):
        submission = get_object_or_404(AssignmentSubmission, id=submission_id)
        
        # Check if teacher owns this assignment
        if submission.assignment.teacher != request.user:
            return Response(
                {'error': 'You do not have permission to evaluate this submission'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        evaluation, created = Evaluation.objects.get_or_create(assignment_submission=submission)
        serializer = TeacherEvaluationSerializer(evaluation, data=request.data, partial=True)
        
        if serializer.is_valid():
            serializer.save(evaluated_by_teacher=request.user)
            submission.status = 'reviewed'
            submission.save()
            return Response(serializer.data)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class MyStudentsView(generics.ListAPIView):
    permission_classes = [IsTeacherPermission]
    serializer_class = MyStudentSerializer
    
    def get_queryset(self):
        return TeacherStudentRelation.objects.filter(
            teacher=self.request.user,
            status='accepted'
        )

class StudentRequestView(generics.CreateAPIView):
    permission_classes = [IsTeacherPermission]
    serializer_class = StudentRequestSerializer

class BulkStudentRequestView(APIView):
    """Allow teachers to request multiple students at once"""
    permission_classes = [IsTeacherPermission]
    
    def post(self, request):
        student_emails = request.data.get('student_emails', [])
        
        if not student_emails:
            return Response(
                {"error": "student_emails is required and must be a non-empty list"}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not isinstance(student_emails, list):
            return Response(
                {"error": "student_emails must be a list"}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        successful_requests = []
        failed_requests = []
        
        for email in student_emails:
            try:
                # Check if student exists
                student = User.objects.get(email=email, role='student')
                
                # Check if relation already exists
                existing_relation = TeacherStudentRelation.objects.filter(
                    teacher=request.user,
                    student=student
                ).first()
                
                if existing_relation:
                    failed_requests.append({
                        "email": email,
                        "error": f"Relationship already exists with status: {existing_relation.status}"
                    })
                    continue
                
                # Create new relation
                relation = TeacherStudentRelation.objects.create(
                    teacher=request.user,
                    student=student,
                    status='pending'
                )
                
                successful_requests.append({
                    "email": email,
                    "student_id": student.id,
                    "relation_id": relation.id,
                    "status": "pending"
                })
                
            except User.DoesNotExist:
                failed_requests.append({
                    "email": email,
                    "error": "Student with this email does not exist"
                })
            except Exception as e:
                failed_requests.append({
                    "email": email,
                    "error": str(e)
                })
        
        return Response({
            "message": f"Processed {len(student_emails)} requests",
            "successful_requests": successful_requests,
            "failed_requests": failed_requests,
            "total_successful": len(successful_requests),
            "total_failed": len(failed_requests)
        }, status=status.HTTP_200_OK)

class TeacherAnalyticsView(APIView):
    permission_classes = [IsTeacherPermission]
    
    def get(self, request):
        teacher = request.user
        period = request.GET.get('period', 'monthly')  # weekly, monthly, yearly
        
        # Get assigned students
        student_relations = TeacherStudentRelation.objects.filter(
            teacher=teacher, status='accepted'
        )
        student_ids = student_relations.values_list('student_id', flat=True)
        
        # Get date range based on period (ONLY for score distribution)
        end_date = timezone.now()
        if period == 'weekly':
            start_date = end_date - timedelta(weeks=12)  # Last 12 weeks
        elif period == 'monthly':
            start_date = end_date - timedelta(days=365)  # Last 12 months
        else:  # yearly
            start_date = end_date - timedelta(days=365*3)  # Last 3 years
        
        # Get evaluations for score distribution (with time filtering)
        score_distribution_evaluations = Evaluation.objects.filter(
            Q(essay__student_id__in=student_ids) | Q(assignment_submission__student_id__in=student_ids),
            evaluated_by_teacher=teacher,
            created_at__gte=start_date
        ).select_related('essay', 'assignment_submission')
        
        # Get ALL evaluations for essay types and category analytics (NO time filtering)
        all_evaluations = Evaluation.objects.filter(
            Q(essay__student_id__in=student_ids) | Q(assignment_submission__student_id__in=student_ids),
            evaluated_by_teacher=teacher
        ).select_related('essay', 'assignment_submission')
        
        # 1. Score Distribution Analysis (with time filtering)
        score_distribution = self._get_score_distribution(score_distribution_evaluations)
        
        # 2. Essay Types Performance Analysis (ALL DATA - no time filtering)
        essay_type_performance = self._get_essay_type_performance(all_evaluations)
        
        # 3. Category Analytics (ALL DATA - no time filtering)
        category_analytics = self._get_category_analytics(all_evaluations)
        
        # 4. Time-based analytics for charts (with time filtering)
        time_analytics = self._get_time_analytics(score_distribution_evaluations, period)
        
        data = {
            'score_distribution': score_distribution,
            'essay_type_performance': essay_type_performance,
            'category_analytics': category_analytics,
        }
        
        return Response(data)
    
    def _get_score_distribution(self, evaluations):
        """Calculate score distribution in ranges: 0-49, 50-69, 70-79, 80-89, 90-100"""
        score_ranges = {
            '0-49': 0,
            '50-69': 0, 
            '70-79': 0,
            '80-89': 0,
            '90-100': 0
        }
        
        for evaluation in evaluations:
            teacher_score = evaluation.total_teacher_score
            if teacher_score is not None:
                if teacher_score <= 49:
                    score_ranges['0-49'] += 1
                elif teacher_score <= 69:
                    score_ranges['50-69'] += 1
                elif teacher_score <= 79:
                    score_ranges['70-79'] += 1
                elif teacher_score <= 89:
                    score_ranges['80-89'] += 1
                else:
                    score_ranges['90-100'] += 1
        
        # Return only count, no percentage
        score_distribution = {}
        for range_key, count in score_ranges.items():
            score_distribution[range_key] = {
                'count': count
            }
        
        return score_distribution
    
    def _get_essay_type_performance(self, evaluations):
        """Calculate average score percentage for each essay type with robust normalization"""
        # Mapping from internal key to display name
        essay_type_mapping = {
            'argumentative': 'Argumentative Essay',
            'narrative': 'Narrative Essay', 
            'literary_analysis': 'Literary Analysis',
            'expository': 'Expository Essay',
            'descriptive': 'Descriptive Essay',
            'compare_contrast': 'Compare/Contrast Essay'
        }
        
        # Build reverse mapping from display name to internal key (case-insensitive)
        display_to_key = {}
        for key, display_name in essay_type_mapping.items():
            display_to_key[display_name.lower()] = key
            # Also add variations
            display_to_key[display_name.lower().replace('/', ' ')] = key
            display_to_key[display_name.lower().replace('/', '_')] = key
            display_to_key[display_name.lower().replace(' ', '_')] = key
        
        # Initialize all types with empty lists
        essay_type_scores = {k: [] for k in essay_type_mapping.keys()}
        
        for evaluation in evaluations:
            teacher_score = evaluation.total_teacher_score
            if teacher_score is None:
                continue
                
            essay_type = None
            # Get essay type from essay or assignment submission
            if evaluation.essay and evaluation.essay.essay_type:
                essay_type = evaluation.essay.essay_type
            elif evaluation.assignment_submission:
                # First try detected_essay_type
                if evaluation.assignment_submission.detected_essay_type:
                    essay_type = evaluation.assignment_submission.detected_essay_type
                # If no detected type, use the assignment's essay type
                elif evaluation.assignment_submission.assignment and evaluation.assignment_submission.assignment.essay_type:
                    essay_type = evaluation.assignment_submission.assignment.essay_type
            
            if essay_type:
                matched_key = None
                essay_type_clean = essay_type.strip()
                
                # Try multiple normalization approaches
                # 1. Direct key match (lowercase with underscores)
                normalized = essay_type_clean.lower().replace(' ', '_').replace('/', '_')
                if normalized in essay_type_scores:
                    matched_key = normalized
                
                # 2. Display name match (case-insensitive)
                elif essay_type_clean.lower() in display_to_key:
                    matched_key = display_to_key[essay_type_clean.lower()]
                
                # 3. Try with spaces replaced by underscores
                elif essay_type_clean.lower().replace(' ', '_') in display_to_key:
                    matched_key = display_to_key[essay_type_clean.lower().replace(' ', '_')]
                
                # 4. Try with slashes replaced by spaces
                elif essay_type_clean.lower().replace('/', ' ') in display_to_key:
                    matched_key = display_to_key[essay_type_clean.lower().replace('/', ' ')]
                
                # 5. Handle special cases with keyword matching
                elif 'compare' in normalized and 'contrast' in normalized:
                    matched_key = 'compare_contrast'
                elif 'literary' in normalized and 'analysis' in normalized:
                    matched_key = 'literary_analysis'
                elif 'argumentative' in normalized:
                    matched_key = 'argumentative'
                elif 'narrative' in normalized:
                    matched_key = 'narrative'
                elif 'expository' in normalized:
                    matched_key = 'expository'
                elif 'descriptive' in normalized:
                    matched_key = 'descriptive'
                
                # Add score if we found a match
                if matched_key:
                    essay_type_scores[matched_key].append(teacher_score)
        
        # Build response: always include all types, null if no data
        essay_type_performance = {}
        for key, display_name in essay_type_mapping.items():
            scores = essay_type_scores[key]
            if scores:
                avg_score = sum(scores) / len(scores)
                essay_type_performance[display_name] = round(avg_score, 2)
            else:
                essay_type_performance[display_name] = None
        
        return essay_type_performance
    
    def _get_category_analytics(self, evaluations):
        """Calculate category performance with proportional percentages"""
        category_totals = {
            'grammar': {'total_score': 0, 'max_possible': 0},
            'clarity': {'total_score': 0, 'max_possible': 0},
            'arguments': {'total_score': 0, 'max_possible': 0},
            'vocabulary': {'total_score': 0, 'max_possible': 0}
        }
        
        evaluation_count = 0
        for evaluation in evaluations:
            if (evaluation.teacher_grammar_score is not None and 
                evaluation.teacher_clarity_score is not None and
                evaluation.teacher_arguments_score is not None and
                evaluation.teacher_vocabulary_score is not None):
                
                evaluation_count += 1
                category_totals['grammar']['total_score'] += evaluation.teacher_grammar_score
                category_totals['grammar']['max_possible'] += 25
                
                category_totals['clarity']['total_score'] += evaluation.teacher_clarity_score
                category_totals['clarity']['max_possible'] += 25
                
                category_totals['arguments']['total_score'] += evaluation.teacher_arguments_score
                category_totals['arguments']['max_possible'] += 30
                
                category_totals['vocabulary']['total_score'] += evaluation.teacher_vocabulary_score
                category_totals['vocabulary']['max_possible'] += 20
        
        # Calculate average percentages for each category
        category_averages = {}
        for category, data in category_totals.items():
            if data['max_possible'] > 0:
                avg_percentage = (data['total_score'] / data['max_possible']) * 100
                category_averages[category] = round(avg_percentage, 2)
            else:
                category_averages[category] = 0
        
        # Calculate proportional percentages
        total_percentage = sum(category_averages.values())
        category_percentages = {}
        if total_percentage > 0:
            for category, avg_percent in category_averages.items():
                proportional_percent = (avg_percent / total_percentage) * 100
                category_percentages[category.capitalize()] = round(proportional_percent, 2)
        else:
            category_percentages = {
                'Grammar': 0, 'Clarity': 0, 'Arguments': 0, 'Vocabulary': 0
            }
        
        return {
            'category_averages': {k.capitalize(): v for k, v in category_averages.items()},
            'category_percentages': category_percentages,
            'total_evaluations': evaluation_count
        }
    
    def _get_time_analytics(self, evaluations, period):
        """Get time-based analytics for charts"""
        time_data = {}
        
        for evaluation in evaluations:
            teacher_score = evaluation.total_teacher_score
            if teacher_score is None:
                continue
                
            created_date = evaluation.created_at
            
            if period == 'weekly':
                # Group by week
                week_start = created_date - timedelta(days=created_date.weekday())
                key = week_start.strftime('%Y-W%U')
                label = week_start.strftime('%b %d, %Y')
            elif period == 'monthly':
                # Group by month
                key = created_date.strftime('%Y-%m')
                label = created_date.strftime('%b %Y')
            else:  # yearly
                # Group by year
                key = created_date.strftime('%Y')
                label = created_date.strftime('%Y')
            
            if key not in time_data:
                time_data[key] = {
                    'label': label,
                    'scores': [],
                    'count': 0
                }
            
            time_data[key]['scores'].append(teacher_score)
            time_data[key]['count'] += 1
        
        # Calculate averages and format for charts
        chart_data = []
        for key in sorted(time_data.keys()):
            data = time_data[key]
            avg_score = sum(data['scores']) / len(data['scores']) if data['scores'] else 0
            chart_data.append({
                'period': data['label'],
                'average_score': round(avg_score, 2),
                'total_evaluations': data['count']
            })
        
        return chart_data

# Additional Assignment APIs
class AssignmentSubmissionListView(generics.ListAPIView):
    """Get all submissions for a specific assignment"""
    permission_classes = [IsTeacherPermission]
    serializer_class = StudentSubmissionSerializer
    
    def get_queryset(self):
        assignment_id = self.kwargs.get('assignment_id')
        assignment = get_object_or_404(Assignment, id=assignment_id, teacher=self.request.user)
        return AssignmentSubmission.objects.filter(assignment=assignment)

class AssignmentSubmissionGradeView(APIView):
    """Grade/evaluate an assignment submission"""
    permission_classes = [IsTeacherPermission]
    
    def post(self, request, submission_id):
        submission = get_object_or_404(AssignmentSubmission, id=submission_id)
        
        # Check if teacher owns this assignment
        if submission.assignment.teacher != request.user:
            return Response(
                {'error': 'You do not have permission to grade this submission'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        evaluation, created = Evaluation.objects.get_or_create(assignment_submission=submission)
        serializer = TeacherEvaluationSerializer(evaluation, data=request.data, partial=True)
        
        if serializer.is_valid():
            serializer.save(evaluated_by_teacher=request.user)
            submission.status = 'reviewed'
            submission.save()
            return Response(serializer.data)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# Essay APIs for Teachers
class TeacherEssayListView(generics.ListAPIView):
    """List all essays from assigned students"""
    permission_classes = [IsTeacherPermission]
    serializer_class = StudentEssaySerializer
    
    def get_queryset(self):
        teacher = self.request.user
        # Get essays from assigned students only
        student_relations = TeacherStudentRelation.objects.filter(
            teacher=teacher, status='accepted'
        )
        student_ids = student_relations.values_list('student_id', flat=True)
        return Essay.objects.filter(student_id__in=student_ids)

class TeacherEssayDetailView(generics.RetrieveAPIView):
    """Get essay details"""
    permission_classes = [IsTeacherPermission]
    serializer_class = StudentEssaySerializer
    
    def get_queryset(self):
        teacher = self.request.user
        student_relations = TeacherStudentRelation.objects.filter(
            teacher=teacher, status='accepted'
        )
        student_ids = student_relations.values_list('student_id', flat=True)
        return Essay.objects.filter(student_id__in=student_ids)

# Evaluation APIs for Teachers
class TeacherEvaluationListView(generics.ListAPIView):
    """List all evaluations by teacher"""
    permission_classes = [IsTeacherPermission]
    serializer_class = TeacherEvaluationSerializer
    
    def get_queryset(self):
        return Evaluation.objects.filter(evaluated_by_teacher=self.request.user)

class TeacherEvaluationDetailView(generics.RetrieveUpdateAPIView):
    """Get/Update evaluation details"""
    permission_classes = [IsTeacherPermission]
    serializer_class = TeacherEvaluationSerializer
    
    def get_queryset(self):
        teacher = self.request.user
        # Get evaluations for teacher's assigned students or created assignments
        student_relations = TeacherStudentRelation.objects.filter(
            teacher=teacher, status='accepted'
        )
        student_ids = student_relations.values_list('student_id', flat=True)
        return Evaluation.objects.filter(
            Q(essay__student_id__in=student_ids) | 
            Q(assignment_submission__assignment__teacher=teacher)
        )

# Additional Teacher-Student Relation APIs
class TeacherStudentRelationCreateView(generics.CreateAPIView):
    """Create teacher-student relation"""
    permission_classes = [IsTeacherPermission]
    
    def post(self, request):
        student_email = request.data.get('student_email')
        if not student_email:
            return Response(
                {'error': 'Student email is required'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            student = User.objects.get(email=student_email, role='student')
        except User.DoesNotExist:
            return Response(
                {'error': 'Student with this email does not exist'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Check if relation already exists
        if TeacherStudentRelation.objects.filter(
            teacher=request.user, student=student
        ).exists():
            return Response(
                {'error': 'Relation with this student already exists'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        relation = TeacherStudentRelation.objects.create(
            teacher=request.user,
            student=student,
            status='pending'
        )
        
        from .serializers import TeacherStudentRelationSerializer
        serializer = TeacherStudentRelationSerializer(relation)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

class TeacherStudentRelationUpdateView(generics.RetrieveUpdateAPIView):
    """Update teacher-student relation status"""
    permission_classes = [IsTeacherPermission]
    
    def get_queryset(self):
        return TeacherStudentRelation.objects.filter(teacher=self.request.user)
    
    def get_serializer_class(self):
        from .serializers import TeacherStudentRelationSerializer
        return TeacherStudentRelationSerializer

class AvailableStudentsView(generics.ListAPIView):
    """List all available students that teacher can request"""
    permission_classes = [IsTeacherPermission]
    
    def get_serializer_class(self):
        from .serializers import AvailableStudentSerializer
        return AvailableStudentSerializer
    
    def get_queryset(self):
        teacher = self.request.user
        
        # Get students that teacher doesn't have a relation with
        existing_relations = TeacherStudentRelation.objects.filter(
            teacher=teacher
        ).values_list('student_id', flat=True)
        
        # Return all students except those already in relations
        return User.objects.filter(
            role='student',
            is_active=True
        ).exclude(id__in=existing_relations)
