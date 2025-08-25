from django.urls import path
from . import views

app_name = 'teachers'

urlpatterns = [
    # Teacher Dashboard
    path('dashboard/', views.TeacherDashboardView.as_view(), name='dashboard'),
    
    # Analytics
    path('analytics/', views.TeacherAnalyticsView.as_view(), name='analytics'),
    
    # Assignment Management APIs
    path('assignments/', views.AssignmentListCreateView.as_view(), name='assignment-list-create'),
    path('assignments/<int:pk>/', views.AssignmentDetailView.as_view(), name='assignment-detail'),
    
    # Assignment Submission APIs
    path('assignments/<int:assignment_id>/submissions/', views.AssignmentSubmissionListView.as_view(), name='assignment-submissions'),
    path('submissions/', views.StudentSubmissionsView.as_view(), name='student-submissions'),
    path('submissions/<int:submission_id>/evaluate/', views.EvaluateSubmissionView.as_view(), name='evaluate-submission'),
    path('submissions/<int:submission_id>/grade/', views.AssignmentSubmissionGradeView.as_view(), name='grade-submission'),
    
    # Essay APIs
    path('essays/', views.TeacherEssayListView.as_view(), name='teacher-essays'),
    path('essays/<int:pk>/', views.TeacherEssayDetailView.as_view(), name='teacher-essay-detail'),
    path('essays/<int:essay_id>/evaluate/', views.EvaluateEssayView.as_view(), name='evaluate-essay'),
    
    # Legacy Essay endpoint (maintain compatibility)
    path('student-essays/', views.StudentEssaysView.as_view(), name='student-essays'),
    
    # Evaluation APIs
    path('evaluations/', views.TeacherEvaluationListView.as_view(), name='teacher-evaluations'),
    path('evaluations/<int:pk>/', views.TeacherEvaluationDetailView.as_view(), name='teacher-evaluation-detail'),
    
    # Teacher-Student Relation APIs
    path('teacher-student-relations/', views.MyStudentsView.as_view(), name='teacher-student-relations-list'),
    path('teacher-student-relations/create/', views.TeacherStudentRelationCreateView.as_view(), name='teacher-student-relation-create'),
    path('teacher-student-relations/<int:pk>/', views.TeacherStudentRelationUpdateView.as_view(), name='teacher-student-relation-update'),
    
    # Student Management (Legacy endpoints)
    path('my-students/', views.MyStudentsView.as_view(), name='my-students'),
    path('students/request/', views.StudentRequestView.as_view(), name='student-request'),
    path('students/bulk-request/', views.BulkStudentRequestView.as_view(), name='bulk-student-request'),
    path('students/available/', views.AvailableStudentsView.as_view(), name='available-students'),
]
