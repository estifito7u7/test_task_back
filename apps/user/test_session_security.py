from unittest.mock import patch
from django.test import override_settings
from django.core.cache import cache
from rest_framework.test import APITestCase, APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from .models import UserAccount


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class SessionSecurityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        self.user = UserAccount.objects.create_user('session@example.com', 'Test', 'User', 'password-test', is_active=True)
        self.csrf = self.client.get('/auth/csrf/').data['csrfToken']

    def post(self, path, data=None):
        return self.client.post('/auth/' + path + '/', data or {}, format='json', HTTP_X_CSRFTOKEN=self.csrf)

    def login(self):
        result = self.post('login', {'email': self.user.email, 'password': 'password-test'})
        self.assertEqual(result.status_code, 200, result.data)
        return result

    def test_login_cookie_and_bearer_only(self):
        result = self.login()
        self.assertTrue(result.cookies['refresh_token']['httponly'])
        self.assertEqual(result.cookies['refresh_token']['max-age'], 604800)
        self.assertNotIn('refresh', result.data)
        self.assertNotIn('access_token', result.cookies)
        self.assertEqual(result['Cache-Control'], 'no-store')
        self.assertEqual(self.client.get('/auth/me/').status_code, 401)
        self.assertEqual(self.client.get('/auth/me/', HTTP_AUTHORIZATION='Bearer ' + result.data['access']).status_code, 200)

    def test_csrf_required_on_session_mutations(self):
        for endpoint in ['login', 'google-login', 'refresh', 'logout']:
            self.assertEqual(self.client.post('/auth/' + endpoint + '/', {}, format='json').status_code, 403)

    def test_rotation_and_replay_rejection(self):
        self.login()
        old = self.client.cookies['refresh_token'].value
        result = self.post('refresh')
        self.assertEqual(result.status_code, 200)
        self.assertNotEqual(old, result.cookies['refresh_token'].value)
        self.client.cookies['refresh_token'] = old
        self.assertEqual(self.post('refresh').status_code, 401)

    def test_disabled_user_cannot_refresh(self):
        self.login()
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.post('refresh').status_code, 401)

    def test_logout_revokes_refresh_and_is_idempotent(self):
        self.login()
        old = self.client.cookies['refresh_token'].value
        self.assertEqual(self.post('logout').status_code, 200)
        self.assertEqual(self.post('logout').status_code, 200)
        self.client.cookies['refresh_token'] = old
        self.assertEqual(self.post('refresh').status_code, 401)

    def test_expired_access_header_does_not_block_refresh(self):
        self.login()
        result = self.client.post('/auth/refresh/', {}, HTTP_X_CSRFTOKEN=self.csrf, HTTP_AUTHORIZATION='Bearer expired')
        self.assertEqual(result.status_code, 200)

    def test_rotation_rolls_back_on_internal_error(self):
        self.login()
        old = self.client.cookies['refresh_token'].value
        with patch('apps.user.views.RefreshToken.for_user', side_effect=RuntimeError('database unavailable')):
            with self.assertRaises(RuntimeError):
                self.post('refresh')
        RefreshToken(old)  # Still usable after the transaction rolled back.
        self.assertEqual(self.post('refresh').status_code, 200)

    def test_untrusted_origin_rejected(self):
        result = self.client.post('/auth/login/', {}, HTTP_X_CSRFTOKEN=self.csrf, HTTP_ORIGIN='https://untrusted.example')
        self.assertEqual(result.status_code, 403)


    def test_profile_update_only_changes_editable_fields(self):
        result = self.login()
        response = self.client.patch('/auth/me/', {'first_name': 'Nuevo', 'last_name': 'Nombre', 'email': 'changed@example.com', 'is_staff': True}, format='json', HTTP_AUTHORIZATION='Bearer ' + result.data['access'])
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Nuevo')
        self.assertEqual(self.user.email, 'session@example.com')
        self.assertFalse(self.user.is_staff)

    def test_profile_rejects_blank_name(self):
        result = self.login()
        response = self.client.patch('/auth/me/', {'first_name': '   '}, format='json', HTTP_AUTHORIZATION='Bearer ' + result.data['access'])
        self.assertEqual(response.status_code, 400)

    def test_profile_rejects_unauthenticated_changes(self):
        self.assertEqual(self.client.patch('/auth/me/', {'first_name': 'No'}).status_code, 401)


    def test_profile_photo_upload(self):
        import io
        import tempfile
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        image = io.BytesIO()
        Image.new('RGB', (4, 4), color='blue').save(image, format='PNG')
        result = self.login()
        with tempfile.TemporaryDirectory() as media:
            with override_settings(MEDIA_ROOT=media):
                photo = SimpleUploadedFile('avatar.png', image.getvalue(), content_type='image/png')
                response = self.client.patch('/auth/me/', {'photo': photo}, format='multipart', HTTP_AUTHORIZATION='Bearer ' + result.data['access'])
                self.assertEqual(response.status_code, 200, response.data)
                self.assertIn('/media/', response.data['photo'])
                self.user.refresh_from_db()
                self.assertTrue(self.user.photo.name.endswith('.png'))

    def test_profile_rejects_invalid_image(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        result = self.login()
        photo = SimpleUploadedFile('avatar.png', b'not an image', content_type='image/png')
        response = self.client.patch('/auth/me/', {'photo': photo}, format='multipart', HTTP_AUTHORIZATION='Bearer ' + result.data['access'])
        self.assertEqual(response.status_code, 400)
