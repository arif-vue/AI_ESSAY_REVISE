from rest_framework import serializers
from django.contrib.auth import get_user_model
from students.models import Essay, Assignment, AssignmentSubmission, Evaluation, TeacherStudentRelation
from authentications.models import UserProfile
from django.db.models import Avg, Count, Q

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

class AssignmentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Assignment
        fields = ['title', 'description', 'due_date', 'essay_type']

class AssignmentDetailSerializer(serializers.ModelSerializer):
    teacher = UserSerializer(read_only=True)
    submissions = serializers.SerializerMethodField()
    submissions_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Assignment
        fields = '__all__'
    
    def get_submissions(self, obj):
        """Get submissions with teacher evaluation scores and comments"""
        from students.models import TeacherStudentRelation
        
        # Get all students assigned to this teacher
        teacher = obj.teacher
        student_relations = TeacherStudentRelation.objects.filter(
            teacher=teacher, status='accepted'
        )
        student_ids = student_relations.values_list('student_id', flat=True)
        
        # Get all students (both assigned and unassigned for comprehensive view)
        from authentications.models import CustomUser
        all_students = CustomUser.objects.filter(role='student')
        
        submissions_data = []
        
        for student in all_students:
            try:
                # Check if student has submitted
                submission = obj.submissions.get(student=student)
                submission_data = {
                    "student": UserSerializer(student, context=self.context).data,
                    "submission_id": submission.id,
                    "status": submission.status,
                    "submitted_at": submission.submitted_at,
                    "content_preview": submission.content[:100] + "..." if submission.content and len(submission.content) > 100 else submission.content,
                    "file_name": submission.file_upload.name if submission.file_upload else None,
                    "submission_text": submission.submission_text,
                }
                
                # Add evaluation data if exists
                if hasattr(submission, 'evaluation'):
                    evaluation = submission.evaluation
                    submission_data.update({
                        # AI Evaluation Scores
                        "ai_grammar_score": evaluation.grammar_score,
                        "ai_clarity_score": evaluation.clarity_score,
                        "ai_arguments_score": evaluation.arguments_score,
                        "ai_vocabulary_score": evaluation.vocabulary_score,
                        "ai_grammar_comment": evaluation.grammar_comment,
                        "ai_clarity_comment": evaluation.clarity_comment,
                        "ai_arguments_comment": evaluation.arguments_comment,
                        "ai_vocabulary_comment": evaluation.vocabulary_comment,
                        "ai_suggestions": evaluation.suggestions,
                        "ai_overall_feedback": evaluation.overall_feedback,
                        
                        # Teacher Evaluation Scores
                        "teacher_grammar_score": evaluation.teacher_grammar_score,
                        "teacher_grammar_comment": evaluation.teacher_grammar_comment,
                        "teacher_clarity_score": evaluation.teacher_clarity_score,
                        "teacher_clarity_comment": evaluation.teacher_clarity_comment,
                        "teacher_arguments_score": evaluation.teacher_arguments_score,
                        "teacher_arguments_comment": evaluation.teacher_arguments_comment,
                        "teacher_vocabulary_score": evaluation.teacher_vocabulary_score,
                        "teacher_vocabulary_comment": evaluation.teacher_vocabulary_comment,
                        "teacher_feedback": evaluation.teacher_feedback,
                        "teacher_general_comment": evaluation.teacher_general_comment,
                        
                        # Total Scores
                        "total_teacher_score": evaluation.total_teacher_score,
                        "total_ai_score": evaluation.total_ai_score,
                    })
                else:
                    # No evaluation yet
                    submission_data.update({
                        # AI Evaluation Scores (null)
                        "ai_grammar_score": None,
                        "ai_clarity_score": None,
                        "ai_arguments_score": None,
                        "ai_vocabulary_score": None,
                        "ai_grammar_comment": None,
                        "ai_clarity_comment": None,
                        "ai_arguments_comment": None,
                        "ai_vocabulary_comment": None,
                        "ai_suggestions": None,
                        "ai_overall_feedback": None,
                        
                        # Teacher Evaluation Scores (null)
                        "teacher_grammar_score": None,
                        "teacher_grammar_comment": None,
                        "teacher_clarity_score": None,
                        "teacher_clarity_comment": None,
                        "teacher_arguments_score": None,
                        "teacher_arguments_comment": None,
                        "teacher_vocabulary_score": None,
                        "teacher_vocabulary_comment": None,
                        "teacher_feedback": None,
                        "teacher_general_comment": None,
                        "total_teacher_score": None,
                        "total_ai_score": None,
                    })
                
                submissions_data.append(submission_data)
                
            except AssignmentSubmission.DoesNotExist:
                # Student hasn't submitted yet - only show assigned students
                if student.id in student_ids:
                    submissions_data.append({
                        "student": UserSerializer(student, context=self.context).data,
                        "submission_id": None,
                        "status": "submit",
                        "submitted_at": None,
                        "content_preview": None,
                        "file_name": None,
                        "submission_text": None,
                        
                        # AI Evaluation Scores (null - no submission)
                        "ai_grammar_score": None,
                        "ai_clarity_score": None,
                        "ai_arguments_score": None,
                        "ai_vocabulary_score": None,
                        "ai_grammar_comment": None,
                        "ai_clarity_comment": None,
                        "ai_arguments_comment": None,
                        "ai_vocabulary_comment": None,
                        "ai_suggestions": None,
                        "ai_overall_feedback": None,
                        
                        # Teacher Evaluation Scores (null - no submission)
                        "teacher_grammar_score": None,
                        "teacher_grammar_comment": None,
                        "teacher_clarity_score": None,
                        "teacher_clarity_comment": None,
                        "teacher_arguments_score": None,
                        "teacher_arguments_comment": None,
                        "teacher_vocabulary_score": None,
                        "teacher_vocabulary_comment": None,
                        "teacher_feedback": None,
                        "teacher_general_comment": None,
                        
                        # Total Scores (null - no submission)
                        "total_teacher_score": None,
                        "total_ai_score": None,
                    })
        
        return submissions_data
    
    def get_submissions_count(self, obj):
        return obj.submissions.count()

class StudentEssaySerializer(serializers.ModelSerializer):
    """Serializer for essays in teacher's view"""
    student = UserSerializer(read_only=True)
    evaluation = serializers.SerializerMethodField()
    essay_text = serializers.SerializerMethodField()
    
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
    total_ai_score = serializers.SerializerMethodField()

    # Teacher evaluation fields
    teacher_grammar_score = serializers.SerializerMethodField()
    teacher_grammar_comment = serializers.SerializerMethodField()
    teacher_clarity_score = serializers.SerializerMethodField()
    teacher_clarity_comment = serializers.SerializerMethodField()
    teacher_arguments_score = serializers.SerializerMethodField()
    teacher_arguments_comment = serializers.SerializerMethodField()
    teacher_vocabulary_score = serializers.SerializerMethodField()
    teacher_vocabulary_comment = serializers.SerializerMethodField()
    teacher_feedback = serializers.SerializerMethodField()
    teacher_general_comment = serializers.SerializerMethodField()
    total_teacher_score = serializers.SerializerMethodField()
    
    class Meta:
        model = Essay
        fields = [
            'id', 'student', 'title', 'essay_type', 'content', 'file_upload', 'essay_text', 'status', 'submitted_at', 'evaluation',
            # AI evaluation fields
            'ai_grammar_score', 'ai_clarity_score', 'ai_arguments_score', 'ai_vocabulary_score',
            'ai_grammar_comment', 'ai_clarity_comment', 'ai_arguments_comment', 'ai_vocabulary_comment',
            'ai_suggestions', 'ai_overall_feedback', 'total_ai_score',
            # Teacher evaluation fields
            'teacher_grammar_score', 'teacher_grammar_comment',
            'teacher_clarity_score', 'teacher_clarity_comment',
            'teacher_arguments_score', 'teacher_arguments_comment',
            'teacher_vocabulary_score', 'teacher_vocabulary_comment',
            'teacher_feedback', 'teacher_general_comment', 'total_teacher_score'
        ]
    
    def get_evaluation(self, obj):
        if hasattr(obj, 'evaluation'):
            from students.serializers import EvaluationSerializer
            return EvaluationSerializer(obj.evaluation).data
        return None
    
    def get_essay_text(self, obj):
        """Get the extracted text content from either content or file upload"""
        return obj.essay_text

    # Helper method to get teacher evaluation for current teacher
    def _get_teacher_evaluation(self, obj):
        """Get teacher evaluation from the requesting teacher"""
        request = self.context.get('request')
        if request and hasattr(request, 'user'):
            teacher = request.user
            # Get evaluation by this specific teacher
            teacher_evaluation = obj.evaluations.filter(evaluated_by=teacher, is_ai_evaluation=False).first()
            return teacher_evaluation
        return None

    # Helper method to get AI evaluation
    def _get_ai_evaluation(self, obj):
        """Get AI evaluation"""
        return obj.evaluations.filter(is_ai_evaluation=True).first()

    # AI evaluation field methods
    def get_ai_grammar_score(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.grammar_score if ai_eval else 0

    def get_ai_clarity_score(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.clarity_score if ai_eval else 0

    def get_ai_arguments_score(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.arguments_score if ai_eval else 0

    def get_ai_vocabulary_score(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.vocabulary_score if ai_eval else 0

    def get_ai_grammar_comment(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.grammar_comment if ai_eval else ""

    def get_ai_clarity_comment(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.clarity_comment if ai_eval else ""

    def get_ai_arguments_comment(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.arguments_comment if ai_eval else ""

    def get_ai_vocabulary_comment(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.vocabulary_comment if ai_eval else ""

    def get_ai_suggestions(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.suggestions if ai_eval else ""

    def get_ai_overall_feedback(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.overall_feedback if ai_eval else ""

    def get_total_ai_score(self, obj):
        ai_eval = self._get_ai_evaluation(obj)
        return ai_eval.total_ai_score if ai_eval else 0

    # Teacher evaluation field methods
    def get_teacher_grammar_score(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_grammar_score if teacher_eval else None

    def get_teacher_grammar_comment(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_grammar_comment if teacher_eval else ""

    def get_teacher_clarity_score(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_clarity_score if teacher_eval else None

    def get_teacher_clarity_comment(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_clarity_comment if teacher_eval else ""

    def get_teacher_arguments_score(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_arguments_score if teacher_eval else None

    def get_teacher_arguments_comment(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_arguments_comment if teacher_eval else ""

    def get_teacher_vocabulary_score(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_vocabulary_score if teacher_eval else None

    def get_teacher_vocabulary_comment(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_vocabulary_comment if teacher_eval else ""

    def get_teacher_feedback(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_feedback if teacher_eval else ""

    def get_teacher_general_comment(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.teacher_general_comment if teacher_eval else ""

    def get_total_teacher_score(self, obj):
        teacher_eval = self._get_teacher_evaluation(obj)
        return teacher_eval.total_teacher_score if teacher_eval else None

class StudentSubmissionSerializer(serializers.ModelSerializer):
    """Serializer for assignment submissions in teacher's view"""
    student = UserSerializer(read_only=True)
    assignment = serializers.StringRelatedField()
    evaluation = serializers.SerializerMethodField()
    submission_text = serializers.SerializerMethodField()
    
    class Meta:
        model = AssignmentSubmission
        fields = ['id', 'student', 'assignment', 'content', 'file_upload', 'submission_text', 'detected_essay_type', 'status', 'submitted_at', 'evaluation']
    
    def get_evaluation(self, obj):
        if hasattr(obj, 'evaluation'):
            from students.serializers import EvaluationSerializer
            return EvaluationSerializer(obj.evaluation).data
        return None
    
    def get_submission_text(self, obj):
        """Get the extracted text content from either text or file upload"""
        return obj.submission_text

class TeacherEvaluationSerializer(serializers.ModelSerializer):
    """Serializer for teacher evaluation"""
    teacher_feedback = serializers.CharField(required=False, allow_blank=True)

    def validate_teacher_feedback(self, value):
        # Accept only the five display strings (case-insensitive) and map to internal values
        if not value:
            return ''
        if not isinstance(value, str):
            raise serializers.ValidationError("teacher_feedback must be a string.")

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

        raise serializers.ValidationError(
            "Invalid value for teacher_feedback. Allowed: 'Inadequate', 'Needs Improvement', 'Satisfactory', 'Good', 'Excellent' (case-insensitive)."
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

class MyStudentSerializer(serializers.ModelSerializer):
    """Serializer for students assigned to teacher"""
    student = UserSerializer(read_only=True)
    student_profile = serializers.SerializerMethodField()
    total_essays = serializers.SerializerMethodField()
    average_score = serializers.SerializerMethodField()
    
    class Meta:
        model = TeacherStudentRelation
        fields = ['id', 'student', 'student_profile', 'status', 'total_essays', 'average_score', 'created_at']
    
    def get_student_profile(self, obj):
        if hasattr(obj.student, 'user_profile'):
            return UserProfileSerializer(obj.student.user_profile).data
        return None
    
    def get_total_essays(self, obj):
        return obj.student.essays.count() + obj.student.submissions.count()
    
    def get_average_score(self, obj):
        # Calculate average score from this teacher's evaluations only
        teacher = obj.teacher
        essay_evaluations = Evaluation.objects.filter(
            essay__student=obj.student,
            evaluated_by=teacher
        )
        submission_evaluations = Evaluation.objects.filter(
            assignment_submission__student=obj.student,
            evaluated_by=teacher
        )
        
        total_scores = []
        for eval in essay_evaluations:
            if eval.total_teacher_score:
                total_scores.append(eval.total_teacher_score)
            elif eval.total_ai_score:
                total_scores.append(eval.total_ai_score)
        
        for eval in submission_evaluations:
            if eval.total_teacher_score:
                total_scores.append(eval.total_teacher_score)
            elif eval.total_ai_score:
                total_scores.append(eval.total_ai_score)
        
        if total_scores:
            return sum(total_scores) / len(total_scores)
        return 0

class TeacherDashboardSerializer(serializers.Serializer):
    """Serializer for teacher dashboard statistics"""
    total_students = serializers.IntegerField()
    total_essays_submitted = serializers.IntegerField()
    pending_reviews = serializers.IntegerField()
    average_score = serializers.FloatField()
    recent_student_essays = StudentEssaySerializer(many=True)

class TeacherAnalyticsSerializer(serializers.Serializer):
    """Serializer for teacher analytics data"""
    score_distribution = serializers.DictField(child=serializers.DictField(child=serializers.IntegerField()))
    essay_type_performance = serializers.DictField()
    category_analytics = serializers.DictField()

class StudentRequestSerializer(serializers.ModelSerializer):
    """Serializer for handling student assignment requests"""
    student_email = serializers.EmailField(write_only=True)
    student = UserSerializer(read_only=True)
    
    class Meta:
        model = TeacherStudentRelation
        fields = ['id', 'student', 'student_email', 'status', 'created_at']
        read_only_fields = ['created_at']
    
    def validate_student_email(self, value):
        try:
            student = User.objects.get(email=value, role='student')
        except User.DoesNotExist:
            raise serializers.ValidationError("Student with this email does not exist.")
        return value
    
    def create(self, validated_data):
        student_email = validated_data.pop('student_email')
        student = User.objects.get(email=student_email, role='student')
        teacher = self.context['request'].user
        
        # Check if relation already exists
        relation, created = TeacherStudentRelation.objects.get_or_create(
            teacher=teacher,
            student=student,
            defaults={'status': 'pending'}
        )
        
        if not created:
            raise serializers.ValidationError("Relation with this student already exists.")
        
        return relation

class TeacherStudentRelationSerializer(serializers.ModelSerializer):
    """Serializer for teacher-student relation management"""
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

class AvailableStudentSerializer(serializers.ModelSerializer):
    """Serializer for available students that teachers can request"""
    profile = serializers.SerializerMethodField()
    total_essays = serializers.SerializerMethodField()
    first_name = serializers.SerializerMethodField()
    last_name = serializers.SerializerMethodField()
    date_joined = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'profile', 'total_essays', 'date_joined']
    
    def get_profile(self, obj):
        if hasattr(obj, 'user_profile'):
            return UserProfileSerializer(obj.user_profile).data
        return None
    
    def get_first_name(self, obj):
        if hasattr(obj, 'user_profile') and obj.user_profile:
            return obj.user_profile.first_name
        return obj.email.split('@')[0]  # Fallback to email username
    
    def get_last_name(self, obj):
        if hasattr(obj, 'user_profile') and obj.user_profile:
            return obj.user_profile.last_name
        return ""
    
    def get_date_joined(self, obj):
        if hasattr(obj, 'user_profile') and obj.user_profile:
            return obj.user_profile.joined_date
        return None
    
    def get_total_essays(self, obj):
        return obj.essays.count() + obj.submissions.count()
