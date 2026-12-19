from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    ProjectFilesView,
    ProjectReviewReportPdfView,
    ReviewTaskHistoryViewSet,
    SaveReviewTasks,
    TaskReviewByProjectView,
    ResubmitTaskReviewView,
    tasks_activity_over_time,
    tasks_priority_summary,
    tasks_status_summary,
)

router = DefaultRouter()
router.register(
    r'review-tasks/history/(?P<project_id>\d+)', 
    ReviewTaskHistoryViewSet, 
    basename='reviewtaskhistory'
)

urlpatterns = [
    path('review-tasks/<int:task_id>/resubmit/', ResubmitTaskReviewView.as_view(), name='resubmit-review'),
    path('project/<int:project_id>/tasks/', TaskReviewByProjectView.as_view(), name='review-tasks-by-project'),
    path('projects/<int:project_id>/files/', ProjectFilesView.as_view(), name='project-files'),
    path('review-tasks/save/', SaveReviewTasks.as_view(), name='save-review-tasks'),
    path('projects/<int:project_id>/tasks/status-summary/', tasks_status_summary),
    path('projects/<int:project_id>/tasks/priority-summary/', tasks_priority_summary),
    path('projects/<int:project_id>/tasks/activity-over-time/', tasks_activity_over_time),
    path('projects/<int:project_id>/review-report/pdf/', ProjectReviewReportPdfView.as_view(), name='project-review-report-pdf'),
    path('', include(router.urls)),
]
