from django.shortcuts import render

# Create your views here.
# project_permissions/views.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from apps.projects.models import Project
from django.contrib.auth.models import User
from .models import ProjectPermission
from .serializers import  ProjectPermissionSerializer
from rest_framework.permissions import IsAuthenticated
# class AssignPermissionsAProject(APIView):
#     def post(self, request, project_id):
#         serializer = ProjectPermissionAssignSerializer(data=request.data)
#         serializer.is_valid(raise_exception=True)

#         user_id = serializer.validated_data['user_id']
#         permissions = serializer.validated_data['permissions']

#         project = get_object_or_404(Project, id=project_id)
#         user = get_object_or_404(User, id=user_id)

#         # Verificar que el usuario está asignado al proyecto
#         if not project.assign.filter(id=user.id).exists():
#             return Response(
#                 {"detail": "User is not assigned to this project."},
#                 status=status.HTTP_400_BAD_REQUEST
#             )

#         # Borrar permisos antiguos (opcional: o modificar)
#         ProjectPermission.objects.filter(user=user, project=project).delete()

#         # Crear nuevos permisos
#         for perm in permissions:
#             ProjectPermission.objects.create(user=user, project=project, permission=perm)

#         return Response({"detail": "Permissions assigned successfully."})
    

class UserProjectPermissionsProject(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, project_id, user_id=None):
        from apps.projects.access import accessible_projects
        project = get_object_or_404(accessible_projects(request.user), id=project_id)
        if user_id is not None and project.in_charge_id != request.user.id and user_id != request.user.id:
            return Response({'detail': 'No autorizado.'}, status=status.HTTP_403_FORBIDDEN)
        
        user = request.user if user_id is None else get_object_or_404(User, id=user_id)

        permissions = ProjectPermission.objects.filter(user=user, project=project)
        serializer = ProjectPermissionSerializer(permissions, many=True)
        return Response(serializer.data)
