from django.urls import path
from . import views

app_name = 'students'

urlpatterns = [
    # Student Dashboard
    path('dashboard/', views.StudentDashboardView.as_view(), name='dashboard'),
    
    # Essay Management APIs
    path('essays/', views.EssayListCreateView.as_view(), name='essay-list-create'),
    path('essays/<int:pk>/', views.EssayDetailView.as_view(), name='essay-detail'),
    path('essays/<int:pk>/suggestions/', views.EssayInlineSuggestionsView.as_view(), name='essay-inline-suggestions'),
    path('essays/<int:pk>/suggestions/accept/', views.EssaySuggestionAcceptView.as_view(), name='essay-suggestion-accept'),
    path('essays/<int:pk>/suggestions/reject/', views.EssaySuggestionRejectView.as_view(), name='essay-suggestion-reject'),
    path('essays/<int:pk>/suggestions/bulk-action/', views.EssaySuggestionBulkActionView.as_view(), name='essay-suggestion-bulk-action'),
    path('essays/recent/', views.RecentEssaysView.as_view(), name='recent-essays'),
    path('essays/compare/upload/', views.EssayCompareUploadView.as_view(), name='essay-compare-upload'),
    
    # Assignment Management APIs
    path('assignments/', views.AssignmentListView.as_view(), name='assignment-list'),
    path('assignments/<int:assignment_id>/submit/', views.AssignmentSubmissionCreateView.as_view(), name='assignment-submit'),
    
    # Assignment Submission APIs
    path('submissions/', views.StudentAssignmentSubmissionsView.as_view(), name='assignment-submissions'),
    path('submissions/<int:pk>/', views.AssignmentSubmissionDetailView.as_view(), name='submission-detail'),
    path('submissions/<int:pk>/update/', views.AssignmentSubmissionUpdateView.as_view(), name='submission-update'),
    
    # Evaluation APIs
    path('evaluations/', views.StudentEvaluationsView.as_view(), name='evaluations'),
    path('evaluations/<int:pk>/', views.EvaluationDetailView.as_view(), name='evaluation-detail'),
    
    # Teacher Relations APIs
    path('teacher-relations/', views.TeacherStudentRelationListView.as_view(), name='teacher-relations'),
    path('teacher-relations/create/', views.TeacherStudentRelationCreateView.as_view(), name='teacher-relation-create'),
    path('teacher-relations/<int:pk>/', views.TeacherStudentRelationUpdateView.as_view(), name='teacher-relation-update'),
    
    # Legacy endpoints (maintain compatibility)
    path('my-teachers/', views.MyTeachersView.as_view(), name='my-teachers'),
    path('teacher-requests/<int:relation_id>/respond/', views.TeacherRequestResponseView.as_view(), name='teacher-request-respond'),
    path('teacher-requests/accept-all/', views.AcceptAllTeacherRequestsView.as_view(), name='accept-all-requests'),
]
