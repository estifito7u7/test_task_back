from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import Template, TemplateImport, TemplateRating


class PublicTemplateTests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.publisher = user_model.objects.create_user(
            email='publisher@example.com',
            first_name='Ana',
            last_name='Pérez',
            password='test-password',
            is_active=True,
        )
        self.reader = user_model.objects.create_user(
            email='reader@example.com',
            first_name='Luis',
            last_name='Mora',
            password='test-password',
            is_active=True,
        )
        self.template = Template.objects.create(
            name='Flujo público',
            description='Una plantilla de prueba',
            columns=['Pendiente', 'Hecho'],
            user=self.publisher,
            published=True,
        )
        self.client.force_authenticate(user=self.reader)

    def import_url(self):
        return f'/api/templates/{self.template.id}/import_template/'

    def test_import_can_only_happen_once_per_user(self):
        first = self.client.post(self.import_url())
        second = self.client.post(self.import_url())

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.data['code'], 'already_imported')
        self.assertEqual(
            TemplateImport.objects.filter(source=self.template, user=self.reader).count(),
            1,
        )
        self.assertEqual(
            Template.objects.filter(user=self.reader, name__startswith='Importado - ').count(),
            1,
        )

        Template.objects.get(id=first.data['template_id']).delete()
        self.assertEqual(self.client.post(self.import_url()).status_code, 409)

    def test_rating_requires_prior_import(self):
        rating_url = '/api/template-ratings/'
        action_url = f'/api/templates/{self.template.id}/rate/'

        self.assertEqual(
            self.client.post(rating_url, {'template': self.template.id, 'rating': 4}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(action_url, {'rating': 4}).status_code,
            403,
        )
        self.assertFalse(TemplateRating.objects.filter(user=self.reader).exists())

        self.assertEqual(self.client.post(self.import_url()).status_code, 201)
        self.assertEqual(
            self.client.post(rating_url, {'template': self.template.id, 'rating': 4}).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(action_url, {'rating': 5}).status_code,
            200,
        )

    def test_public_list_exposes_publisher_and_import_status(self):
        url = '/api/templates/?published=true'
        first = self.client.get(url)
        self.assertEqual(first.status_code, 200)
        item = next(item for item in first.data['results'] if item['id'] == self.template.id)
        self.assertEqual(item['user']['first_name'], 'Ana')
        self.assertEqual(item['user']['last_name'], 'Pérez')
        self.assertFalse(item['has_imported'])

        self.client.post(self.import_url())
        second = self.client.get(url)
        item = next(item for item in second.data['results'] if item['id'] == self.template.id)
        self.assertTrue(item['has_imported'])

    def test_another_user_can_import_the_same_template(self):
        self.assertEqual(self.client.post(self.import_url()).status_code, 201)
        other = get_user_model().objects.create_user(
            email='other@example.com',
            first_name='Eva',
            last_name='Solís',
            password='test-password',
            is_active=True,
        )
        self.client.force_authenticate(user=other)
        self.assertEqual(self.client.post(self.import_url()).status_code, 201)
