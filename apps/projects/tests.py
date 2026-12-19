from django.utils import timezone
from rest_framework.test import APITestCase

from apps.projects.models import ArchivedProject
from apps.user.models import UserAccount

class ArchivedProjectsListTests(APITestCase):
    def test_search_priority_pagination_and_scope(self):
        user = UserAccount.objects.create_user('archive-owner@example.com', 'Ana', 'Owner', 'pass', is_active=True)
        other = UserAccount.objects.create_user('archive-other@example.com', 'Other', 'Owner', 'pass', is_active=True)
        for index in range(9):
            ArchivedProject.objects.create(
                original_id=index + 1, code=f'A-{index}', name=f'Proyecto {index}',
                description='Archivo de prueba', in_charge=user,
                priority='High' if index == 0 else 'Low', date_created=timezone.now(),
            )
        ArchivedProject.objects.create(
            original_id=100, code='SECRET', name='Oculto', description='Privado',
            in_charge=other, priority='High', date_created=timezone.now(),
        )
        self.client.force_authenticate(user)
        first = self.client.get('/api/archived-projects/')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data['count'], 9)
        self.assertEqual(len(first.data['results']), 8)
        self.assertEqual(self.client.get('/api/archived-projects/', {'page': 2}).data['count'], 9)
        self.assertEqual(len(self.client.get('/api/archived-projects/', {'page': 2}).data['results']), 1)
        filtered = self.client.get('/api/archived-projects/', {'search': 'A-0', 'priority': 'High'})
        self.assertEqual(filtered.data['count'], 1)
        self.assertEqual(filtered.data['results'][0]['code'], 'A-0')
        self.assertEqual(self.client.get('/api/archived-projects/', {'search': 'SECRET'}).data['count'], 0)
