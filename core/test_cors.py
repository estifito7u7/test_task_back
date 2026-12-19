import json

from django.conf import settings
from django.test import Client, TestCase


class LocalCorsTests(TestCase):
    allowed_origins = (
        'http://localhost:3000',
        'http://127.0.0.1:3000',
    )

    def test_notification_preflight_allows_only_configured_local_origins(self):
        client = Client()
        for origin in self.allowed_origins:
            response = client.options(
                '/api/notifications/read-all/',
                HTTP_ORIGIN=origin,
                HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
                HTTP_ACCESS_CONTROL_REQUEST_HEADERS=(
                    'authorization,content-type,x-csrftoken'
                ),
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Access-Control-Allow-Origin'], origin)
            self.assertEqual(response['Access-Control-Allow-Credentials'], 'true')
            self.assertIn('authorization', response['Access-Control-Allow-Headers'])
            self.assertIn('x-csrftoken', response['Access-Control-Allow-Headers'])

        denied = client.options(
            '/api/notifications/read-all/',
            HTTP_ORIGIN='http://attacker.example',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
        )
        self.assertNotIn('Access-Control-Allow-Origin', denied)

    def test_csrf_cookie_and_origin_work_for_local_session_requests(self):
        client = Client(enforce_csrf_checks=True)
        origin = 'http://127.0.0.1:3000'
        csrf_response = client.get('/auth/csrf/', HTTP_ORIGIN=origin)
        self.assertEqual(csrf_response.status_code, 200)
        self.assertEqual(csrf_response['Access-Control-Allow-Origin'], origin)
        csrf_token = json.loads(csrf_response.content)['csrfToken']
        cookie = csrf_response.cookies['csrftoken']
        self.assertEqual(cookie['samesite'], 'Lax')
        self.assertFalse(cookie['secure'])

        login_response = client.post(
            '/auth/login/',
            data=json.dumps({'email': 'missing@example.com', 'password': 'invalid'}),
            content_type='application/json',
            HTTP_ORIGIN=origin,
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertNotEqual(login_response.status_code, 403)
        self.assertEqual(login_response['Access-Control-Allow-Origin'], origin)

    def test_default_configuration_is_explicit(self):
        self.assertFalse(settings.CORS_ALLOW_ALL_ORIGINS)
        self.assertEqual(settings.CORS_ALLOWED_ORIGINS, list(self.allowed_origins))
        self.assertEqual(settings.CSRF_TRUSTED_ORIGINS, list(self.allowed_origins))
        self.assertTrue(settings.CORS_ALLOW_CREDENTIALS)
