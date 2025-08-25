from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Essay, Assignment, AssignmentSubmission, Evaluation, TeacherStudentRelation
from authentications.models import UserProfile

User = get_user_model()

class UserSerializer(serializers.ModelSerializer):
    first_name = serializers.SerializerMethodField()
    last_name = serializers.SerializerMethodField()
    full_name = serializers.SerializerMethodField()
    profile_picture = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = ['id', 'email', 'role', 'is_verified', 'first_name', 'last_name', 'full_name', 'profile_picture']
    
    def get_first_name(self, obj):
        if hasattr(obj, 'user_profile') and obj.user_profile:
            return obj.user_profile.first_name
        return ""
    
    def get_last_name(self, obj):
        if hasattr(obj, 'user_profile') and obj.user_profile:
            return obj.user_profile.last_name
        return ""
    
    def get_full_name(self, obj):
        if hasattr(obj, 'user_profile') and obj.user_profile:
            first = obj.user_profile.first_name or ""
            last = obj.user_profile.last_name or ""
            return f"{first} {last}".strip()
        return obj.email.split('@')[0]  # Fallback to email username
    
    def get_profile_picture(self, obj):
        if hasattr(obj, 'user_profile') and obj.user_profile and obj.user_profile.profile_picture:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.user_profile.profile_picture.url)
            return obj.user_profile.profile_picture.url
        return None

class UserProfileSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = UserProfile
        fields = ['user', 'first_name', 'last_name', 'phone_number', 'profile_picture', 'address', 'joined_date']

class EssaySerializer(serializers.ModelSerializer):
    student = UserSerializer(read_only=True)
    essay_text = serializers.SerializerMethodField()
    updated_text = serializers.SerializerMethodField()
    
    # Multiple AI evaluations
    ai_evaluations = serializers.SerializerMethodField()
    total_ai_evaluations = serializers.SerializerMethodField()
    
    # Multiple teacher evaluations
    teacher_evaluations = serializers.SerializerMethodField()
    total_teacher_evaluations = serializers.SerializerMethodField()
    
    class Meta:
        model = Essay
        fields = '__all__'
        read_only_fields = ['student', 'submitted_at', 'updated_at', 'essay_type']
    
    def get_essay_text(self, obj):
        """Get the extracted text content from file (original essay for teachers)"""
        return obj.essay_text
    
    def get_updated_text(self, obj):
        """Get updated text for students"""
        return obj.student_essay_text
    
    def get_ai_evaluations(self, obj):
        """Get all AI evaluations for this essay with complete data"""
        ai_evaluations = obj.evaluations.filter(is_ai_evaluation=True)
        return [{
            'evaluation_id': eval.id,
            'scores': {
                'ai_grammar_score': eval.grammar_score,
                'ai_clarity_score': eval.clarity_score,
                'ai_arguments_score': eval.arguments_score,
                'ai_vocabulary_score': eval.vocabulary_score,
                'total_ai_score': eval.total_ai_score,
                'max_possible_score': 100,
                'percentage': round((eval.total_ai_score / 100) * 100, 2) if eval.total_ai_score else 0
            },
            'detailed_comments': {
                'ai_grammar_comment': eval.grammar_comment or "",
                'ai_clarity_comment': eval.clarity_comment or "",
                'ai_arguments_comment': eval.arguments_comment or "",
                'ai_vocabulary_comment': eval.vocabulary_comment or "",
            },
            'ai_feedback': {
                'suggestions': eval.suggestions or "",
                'overall_feedback': eval.overall_feedback or "",
            },
            'evaluation_timestamps': {
                'created_at': eval.created_at,
                'updated_at': eval.updated_at,
            }
        } for eval in ai_evaluations]
    
    def get_total_ai_evaluations(self, obj):
        """Get the count of AI evaluations"""
        return obj.evaluations.filter(is_ai_evaluation=True).count()
    
    def get_teacher_evaluations(self, obj):
        """Get all teacher evaluations for this essay with complete data"""
        # Teacher evaluations for essays are identified by is_ai_evaluation=False
        # and having either evaluated_by (for essays) or evaluated_by_teacher (for submissions)
        teacher_evaluations = obj.evaluations.filter(is_ai_evaluation=False)
        
        result = []
        for eval in teacher_evaluations:
            # For essays, teacher info is in evaluated_by field
            # For submissions, teacher info is in evaluated_by_teacher field
            teacher = eval.evaluated_by or eval.evaluated_by_teacher
            if teacher:
                # Get teacher feedback display name
                teacher_feedback_display = ""
                if eval.teacher_feedback:
                    feedback_choices = dict(eval.FEEDBACK_CHOICES)
                    teacher_feedback_display = feedback_choices.get(eval.teacher_feedback, eval.teacher_feedback)
                
                result.append({
                    'evaluation_id': eval.id,
                    'teacher_info': {
                        'teacher_id': teacher.id,
                        'teacher_email': teacher.email,
                        'teacher_name': self.get_teacher_name(teacher),
                    },
                    'scores': {
                        'teacher_grammar_score': eval.teacher_grammar_score,
                        'teacher_clarity_score': eval.teacher_clarity_score,
                        'teacher_arguments_score': eval.teacher_arguments_score,
                        'teacher_vocabulary_score': eval.teacher_vocabulary_score,
                        'total_teacher_score': eval.total_teacher_score,
                        'max_possible_score': 100,
                        'percentage': round((eval.total_teacher_score / 100) * 100, 2) if eval.total_teacher_score else 0
                    },
                    'detailed_comments': {
                        'teacher_grammar_comment': eval.teacher_grammar_comment or "",
                        'teacher_clarity_comment': eval.teacher_clarity_comment or "",
                        'teacher_arguments_comment': eval.teacher_arguments_comment or "",
                        'teacher_vocabulary_comment': eval.teacher_vocabulary_comment or "",
                    },
                    'overall_feedback': {
                        'teacher_feedback_code': eval.teacher_feedback,
                        'teacher_feedback_display': teacher_feedback_display,
                        'teacher_general_comment': eval.teacher_general_comment or "",
                    },
                    'evaluation_timestamps': {
                        'created_at': eval.created_at,
                        'updated_at': eval.updated_at,
                    }
                })
        return result
    
    def get_total_teacher_evaluations(self, obj):
        """Get the count of teacher evaluations"""
        return obj.evaluations.filter(is_ai_evaluation=False).count()
    
    def get_teacher_name(self, teacher):
        """Get teacher's full name"""
        if hasattr(teacher, 'user_profile') and teacher.user_profile:
            first = teacher.user_profile.first_name or ""
            last = teacher.user_profile.last_name or ""
            full_name = f"{first} {last}".strip()
            return full_name if full_name else teacher.email.split('@')[0]
        return teacher.email.split('@')[0]

class EssayCreateSerializer(serializers.ModelSerializer):
    suggestion_level = serializers.ChoiceField(
        choices=Essay.SUGGESTION_LEVELS,
        default='Medium - Balanced suggestions',
        help_text="Choose suggestion intensity level"
    )
    coaching_level = serializers.ChoiceField(
        choices=Essay.COACHING_LEVELS,
        default='Medium - Balanced feedback',
        help_text="Choose feedback detail level"
    )
    
    class Meta:
        model = Essay
        fields = ['title', 'file_upload', 'suggestion_level', 'coaching_level']
    
    def validate(self, attrs):
        """Validate that file_upload is provided"""
        if not attrs.get('file_upload'):
            raise serializers.ValidationError("File upload is required for essay creation.")
        return attrs

class AssignmentSerializer(serializers.ModelSerializer):
    teacher = UserSerializer(read_only=True)
    teacher_name = serializers.SerializerMethodField()
    submissions_count = serializers.SerializerMethodField()
    my_submission_status = serializers.SerializerMethodField()
    my_submission_id = serializers.SerializerMethodField()
    assignment_status = serializers.SerializerMethodField()  # For dashboard display
    
    class Meta:
        model = Assignment
        fields = '__all__'
        read_only_fields = ['teacher', 'created_at', 'updated_at']
    
    def get_teacher_name(self, obj):
        """Get teacher's full name"""
        if hasattr(obj.teacher, 'user_profile') and obj.teacher.user_profile:
            first = obj.teacher.user_profile.first_name or ""
            last = obj.teacher.user_profile.last_name or ""
            full_name = f"{first} {last}".strip()
            return full_name if full_name else obj.teacher.email.split('@')[0]
        return obj.teacher.email.split('@')[0]
    
    def get_submissions_count(self, obj):
        return obj.submissions.count()
    
    def get_my_submission_status(self, obj):
        """Get the current user's submission status for this assignment"""
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            try:
                submission = obj.submissions.get(student=request.user)
                return submission.status
            except AssignmentSubmission.DoesNotExist:
                return None
        return None
    
    def get_my_submission_id(self, obj):
        """Get the current user's submission ID for this assignment"""
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            try:
                submission = obj.submissions.get(student=request.user)
                return submission.id
            except AssignmentSubmission.DoesNotExist:
                return None
        return None
    
    def get_assignment_status(self, obj):
        """
        Get assignment status for student dashboard:
        - 'submit': No submission yet (student should submit)
        - 'pending': Submitted, waiting for teacher review
        - 'reviewed': Teacher has reviewed the submission
        """
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            try:
                submission = obj.submissions.get(student=request.user)
                return submission.status  # 'pending' or 'reviewed'
            except AssignmentSubmission.DoesNotExist:
                return 'submit'  # No submission yet
        return 'submit'

class AssignmentSubmissionSerializer(serializers.ModelSerializer):
    student = UserSerializer(read_only=True)
    assignment = AssignmentSerializer(read_only=True)
    total_ai_score = serializers.SerializerMethodField()
    total_teacher_score = serializers.SerializerMethodField()
    submission_text = serializers.SerializerMethodField()
    
    # AI evaluation fields
    ai_grammar_score = serializers.SerializerMethodField()
    ai_clarity_score = serializers.SerializerMethodField()
    ai_arguments_score = serializers.SerializerMethodField()
    ai_vocabulary_score = serializers.SerializerMethodField()
    ai_grammar_comment = serializers.SerializerMethodField()
    ai_clarity_comment = serializers.SerializerMethodField()
    ai_arguments_comment = serializers.SerializerMethodField()
    ai_vocabulary_comment = serializers.SerializerMethodField()
    ai_suggestions = serializers.SerializerMethodField()
    ai_overall_feedback = serializers.SerializerMethodField()
    
    # Teacher evaluation fields
    teacher_grammar_score = serializers.SerializerMethodField()
    teacher_clarity_score = serializers.SerializerMethodField()
    teacher_arguments_score = serializers.SerializerMethodField()
    teacher_vocabulary_score = serializers.SerializerMethodField()
    teacher_grammar_comment = serializers.SerializerMethodField()
    teacher_clarity_comment = serializers.SerializerMethodField()
    teacher_arguments_comment = serializers.SerializerMethodField()
    teacher_vocabulary_comment = serializers.SerializerMethodField()
    teacher_feedback = serializers.SerializerMethodField()
    teacher_general_comment = serializers.SerializerMethodField()
    
    class Meta:
        model = AssignmentSubmission
        fields = '__all__'
        read_only_fields = ['student', 'assignment', 'submitted_at', 'updated_at']
    
    def get_total_ai_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.total_ai_score
        return None
    
    def get_total_teacher_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.total_teacher_score
        return None
    
    def get_submission_text(self, obj):
        """Get the extracted text content from either text or file upload"""
        return obj.submission_text
    
    # AI evaluation methods
    def get_ai_grammar_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.grammar_score
        return None
    
    def get_ai_clarity_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.clarity_score
        return None
    
    def get_ai_arguments_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.arguments_score
        return None
    
    def get_ai_vocabulary_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.vocabulary_score
        return None
    
    def get_ai_grammar_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.grammar_comment
        return None
    
    def get_ai_clarity_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.clarity_comment
        return None
    
    def get_ai_arguments_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.arguments_comment
        return None
    
    def get_ai_vocabulary_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.vocabulary_comment
        return None
    
    def get_ai_suggestions(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.suggestions
        return None
    
    def get_ai_overall_feedback(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.overall_feedback
        return None
    
    # Teacher evaluation methods
    def get_teacher_grammar_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_grammar_score
        return None
    
    def get_teacher_clarity_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_clarity_score
        return None
    
    def get_teacher_arguments_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_arguments_score
        return None
    
    def get_teacher_vocabulary_score(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_vocabulary_score
        return None
    
    def get_teacher_grammar_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_grammar_comment
        return None
    
    def get_teacher_clarity_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_clarity_comment
        return None
    
    def get_teacher_arguments_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_arguments_comment
        return None
    
    def get_teacher_vocabulary_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_vocabulary_comment
        return None
    
    def get_teacher_feedback(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_feedback
        return None
    
    def get_teacher_general_comment(self, obj):
        if hasattr(obj, 'evaluation'):
            return obj.evaluation.teacher_general_comment
        return None

class AssignmentSubmissionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssignmentSubmission
        fields = ['content', 'file_upload', 'detected_essay_type', 'suggestion_level', 'coaching_level']
    
    def validate(self, attrs):
        """Validate that either content or file_upload is provided, but not both"""
        content = attrs.get('content')
        file_upload = attrs.get('file_upload')
        
        if content and file_upload:
            raise serializers.ValidationError("Select only one: text OR file.")
        
        if not content and not file_upload:
            raise serializers.ValidationError("You must submit either text OR file.")
        
        return attrs

class EvaluationSerializer(serializers.ModelSerializer):
    evaluated_by_teacher = UserSerializer(read_only=True)
    total_ai_score = serializers.ReadOnlyField()
    total_teacher_score = serializers.ReadOnlyField()
    
    class Meta:
        model = Evaluation
        fields = '__all__'
        read_only_fields = ['essay', 'assignment_submission', 'evaluated_by_teacher', 'created_at', 'updated_at']

class TeacherEvaluationSerializer(serializers.ModelSerializer):
    """Serializer for teacher evaluation updates"""
    # Use CharField so we can accept display strings (case-insensitive)
    # and normalize them in validate_teacher_feedback.
    teacher_feedback = serializers.CharField(required=False, allow_blank=True)

    def validate_teacher_feedback(self, value):
        # Only accept the five display strings (case-insensitive).
        # Map the allowed display strings to the internal choice values.
        if not isinstance(value, str):
            raise serializers.ValidationError(
                "Invalid value for teacher_feedback. Must be a string."
            )

        normalized = value.strip().lower()
        display_to_internal = {
            'inadequate': 'inadequate',
            'needs improvement': 'needs_improvement',
            'satisfactory': 'satisfactory',
            'good': 'good',
            'excellent': 'excellent',
        }

        if normalized in display_to_internal:
            return display_to_internal[normalized]

        # Reject internal values like 'needs_improvement' (underscore) or any other variants
        raise serializers.ValidationError(
            "Invalid value for teacher_feedback. Allowed values (case-insensitive display): 'Inadequate', 'Needs Improvement', 'Satisfactory', 'Good', 'Excellent'."
        )

    class Meta:
        model = Evaluation
        fields = [
            'teacher_grammar_score', 'teacher_clarity_score', 
            'teacher_arguments_score', 'teacher_vocabulary_score',
            'teacher_grammar_comment', 'teacher_clarity_comment',
            'teacher_arguments_comment', 'teacher_vocabulary_comment',
            'teacher_feedback', 'teacher_general_comment'
        ]

class TeacherStudentRelationSerializer(serializers.ModelSerializer):
    teacher = UserSerializer(read_only=True)
    student = UserSerializer(read_only=True)
    teacher_profile = serializers.SerializerMethodField()
    student_profile = serializers.SerializerMethodField()
    
    class Meta:
        model = TeacherStudentRelation
        fields = '__all__'
        read_only_fields = ['teacher', 'student', 'created_at', 'updated_at']
    
    def get_teacher_profile(self, obj):
        if hasattr(obj.teacher, 'user_profile'):
            return UserProfileSerializer(obj.teacher.user_profile).data
        return None
    
    def get_student_profile(self, obj):
        if hasattr(obj.student, 'user_profile'):
            return UserProfileSerializer(obj.student.user_profile).data
        return None

class StudentDashboardSerializer(serializers.Serializer):
    """Serializer for student dashboard statistics"""
    total_essays = serializers.IntegerField()
    total_assignments = serializers.IntegerField()
    teacher_feedback_count = serializers.IntegerField()
    average_score = serializers.FloatField()
    recent_essays = EssaySerializer(many=True)

class TeacherStudentRelationCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating teacher-student relations"""
    teacher_email = serializers.EmailField(write_only=True, required=False)
    student_email = serializers.EmailField(write_only=True, required=False)
    
    class Meta:
        model = TeacherStudentRelation
        fields = ['teacher_email', 'student_email', 'status']
        read_only_fields = ['status']
