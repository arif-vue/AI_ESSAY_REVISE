from django.contrib import admin
from .models import Essay, Assignment, AssignmentSubmission, Evaluation, TeacherStudentRelation

@admin.register(Essay)
class EssayAdmin(admin.ModelAdmin):
    list_display = ['title', 'student', 'essay_type', 'status', 'submitted_at']
    list_filter = ['essay_type', 'status', 'suggestion_level', 'coaching_level']
    search_fields = ['title', 'student__email']
    ordering = ['-submitted_at']

@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ['title', 'teacher', 'due_date', 'created_at']
    list_filter = ['essay_type', 'due_date']
    search_fields = ['title', 'teacher__email']
    ordering = ['-created_at']

@admin.register(AssignmentSubmission)
class AssignmentSubmissionAdmin(admin.ModelAdmin):
    list_display = ['assignment', 'student', 'detected_essay_type', 'status', 'submitted_at']
    list_filter = ['detected_essay_type', 'status', 'suggestion_level', 'coaching_level']
    search_fields = ['assignment__title', 'student__email']
    ordering = ['-submitted_at']

@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'total_ai_score', 'total_teacher_score', 'evaluated_by_teacher']
    list_filter = ['teacher_feedback', 'evaluated_by_teacher']
    search_fields = ['essay__title', 'assignment_submission__assignment__title']
    ordering = ['-created_at']

@admin.register(TeacherStudentRelation)
class TeacherStudentRelationAdmin(admin.ModelAdmin):
    list_display = ['teacher', 'student', 'status', 'created_at']
    list_filter = ['status']
    search_fields = ['teacher__email', 'student__email']
    ordering = ['-created_at']
