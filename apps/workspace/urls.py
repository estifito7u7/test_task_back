from django.urls import path
from .views import WorkspaceProjectDetailView, WorkspaceProjectsView, WorkspaceTasksView

app_name = 'workspace'

urlpatterns = [
    path('tasks/', WorkspaceTasksView.as_view(), name='tasks'),
    path('projects/', WorkspaceProjectsView.as_view(), name='projects'),
    path('projects/<int:project_id>/details/', WorkspaceProjectDetailView.as_view(), name='project-details'),
]
