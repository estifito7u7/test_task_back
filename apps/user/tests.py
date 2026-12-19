import re
import smtplib
import io
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.test import override_settings
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from PIL import Image
from rest_framework.test import APITestCase

from core.images import MAX_IMAGE_DIMENSION, MAX_IMAGE_UPLOAD_SIZE
from .models import UserAccount


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    FRONTEND_URL='https://app.example.test',
)
class PasswordResetEmailTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = UserAccount.objects.create_user(
            email='reset@example.com',
            first_name='Ana',
            last_name='Pérez',
            password='old-password',
            is_active=True,
        )

    def test_reset_request_sends_a_usable_link(self):
        response = self.client.post('/auth/password-reset/', {'email': self.user.email})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.user.email])
        match = re.search(
            r'https://app\.example\.test/reset-password/([^/]+)/([^/]+)/',
            message.body,
        )
        self.assertIsNotNone(match)
        uid, token = match.groups()
        self.assertEqual(force_str(urlsafe_base64_decode(uid)), str(self.user.pk))
        self.assertTrue(PasswordResetTokenGenerator().check_token(self.user, token))
        self.assertIn('https://app.example.test/reset-password/', message.alternatives[0][0])

        confirmation = self.client.post(
            f'/auth/password-reset-confirm/{uid}/{token}/',
            {'new_password': 'NewPassword123'},
        )
        self.assertEqual(confirmation.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewPassword123'))

    def test_delivery_failure_does_not_claim_success_or_consume_limit(self):
        with patch('apps.user.views.EmailMultiAlternatives.send', side_effect=smtplib.SMTPException):
            response = self.client.post('/auth/password-reset/', {'email': self.user.email})

        self.assertEqual(response.status_code, 503)
        self.assertEqual(cache.get(f'reset_{self.user.email}', 0), 0)

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',
        EMAIL_HOST_PASSWORD='',
    )
    def test_missing_smtp_password_is_reported(self):
        response = self.client.post('/auth/password-reset/', {'email': self.user.email})

        self.assertEqual(response.status_code, 503)
        self.assertEqual(len(mail.outbox), 0)

    def test_resend_activation_delivers_the_new_code(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])

        response = self.client.post('/auth/resend-activation/', {'email': self.user.email})

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.user.activation_code, mail.outbox[0].body)
        self.assertIn(self.user.activation_code, mail.outbox[0].alternatives[0][0])
        self.assertIn('/activate/', mail.outbox[0].alternatives[0][0])

    def test_registration_sends_activation_email(self):
        response = self.client.post('/auth/register/', {
            'email': 'new@example.com',
            'first_name': 'Eva',
            'last_name': 'Solís',
            'password': 'Password123',
            're_password': 'Password123',
        })

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['new@example.com'])
        self.assertFalse(UserAccount.objects.get(email='new@example.com').photo)

    def test_registration_rolls_back_when_email_fails(self):
        with patch('apps.user.views.EmailMultiAlternatives.send', side_effect=smtplib.SMTPException):
            response = self.client.post('/auth/register/', {
                'email': 'new@example.com',
                'first_name': 'Eva',
                'last_name': 'Solís',
                'password': 'Password123',
                're_password': 'Password123',
            })

        self.assertEqual(response.status_code, 503)
        self.assertFalse(UserAccount.objects.filter(email='new@example.com').exists())


@override_settings(GOOGLE_CLIENT_ID='google-client-id')
class AccountProviderCollisionTests(APITestCase):
    def setUp(self):
        csrf_response = self.client.get('/auth/csrf/')
        self.csrf_token = csrf_response.data['csrfToken']

    def google_login(self, email):
        verified_claims = {
            'aud': 'google-client-id',
            'email': email,
            'given_name': 'Ana',
            'family_name': 'Pérez',
        }
        with patch('apps.user.views.id_token.verify_oauth2_token', return_value=verified_claims):
            return self.client.post(
                '/auth/google-login/',
                {'token': 'valid-test-token'},
                format='json',
                HTTP_X_CSRFTOKEN=self.csrf_token,
            )

    def test_google_login_cannot_authenticate_a_local_account(self):
        UserAccount.objects.create_user(
            email='person@example.com',
            first_name='Ana',
            last_name='Pérez',
            password='Password123',
            is_active=True,
        )

        response = self.google_login('PERSON@EXAMPLE.COM')

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'account_provider_conflict')
        self.assertEqual(UserAccount.objects.count(), 1)

    def test_registration_cannot_duplicate_a_google_account_with_different_case(self):
        UserAccount.objects.create_user(
            email='person@example.com',
            first_name='Ana',
            last_name='Pérez',
            password=None,
            is_active=True,
            auth_provider=UserAccount.PROVIDER_GOOGLE,
        )

        response = self.client.post('/auth/register/', {
            'email': 'PERSON@EXAMPLE.COM',
            'first_name': 'Ana',
            'last_name': 'Pérez',
            'password': 'Password123',
            're_password': 'Password123',
        })

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'account_provider_conflict')
        self.assertEqual(UserAccount.objects.count(), 1)

    def test_password_login_stays_blocked_for_a_google_account_case_insensitively(self):
        UserAccount.objects.create_user(
            email='person@example.com',
            first_name='Ana',
            last_name='Pérez',
            password='Password123',
            is_active=True,
            auth_provider=UserAccount.PROVIDER_GOOGLE,
        )

        response = self.client.post(
            '/auth/login/',
            {'email': 'PERSON@EXAMPLE.COM', 'password': 'Password123'},
            format='json',
            HTTP_X_CSRFTOKEN=self.csrf_token,
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'account_provider_conflict')
        self.assertEqual(UserAccount.objects.count(), 1)


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    FRONTEND_URL='https://app.example.test',
)
class RegistrationPhotoTests(APITestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        self.media_path = Path(self.media.name)
        media_override = override_settings(MEDIA_ROOT=self.media.name)
        media_override.enable()
        self.addCleanup(media_override.disable)

    @staticmethod
    def jpeg_upload(name='profile.jpg', size=(3000, 1500), pad_to=None):
        image = Image.effect_noise(size, 80).convert('RGB')
        data = io.BytesIO()
        image.save(data, 'JPEG', quality=95)
        payload = data.getvalue()
        if pad_to is not None:
            if len(payload) > pad_to:
                raise AssertionError('Fixture is larger than requested padded size')
            payload += b'\0' * (pad_to - len(payload))
        return SimpleUploadedFile(name, payload, content_type='image/jpeg'), len(payload)

    @staticmethod
    def registration_data(email, photo=None):
        data = {
            'email': email,
            'first_name': 'Photo',
            'last_name': 'Registration',
            'password': 'Password123',
            're_password': 'Password123',
        }
        if photo is not None:
            data['photo'] = photo
        return data

    def test_registration_persists_optimized_photo_and_protects_download(self):
        photo, original_size = self.jpeg_upload()
        response = self.client.post(
            '/auth/register/',
            self.registration_data('photo-register@example.com', photo),
            format='multipart',
        )

        self.assertEqual(response.status_code, 201, response.data)
        user = UserAccount.objects.get(email='photo-register@example.com')
        self.assertTrue(user.photo)
        self.assertLess(user.photo.size, original_size)
        with Image.open(user.photo.path) as stored:
            self.assertLessEqual(max(stored.size), MAX_IMAGE_DIMENSION)

        self.client.force_authenticate(user)
        download = self.client.get(user.photo.url)
        self.assertEqual(download.status_code, 200)
        download.close()

        outsider = UserAccount.objects.create_user(
            'photo-outsider@example.com', 'Photo', 'Outsider', 'Password123', is_active=True
        )
        self.client.force_authenticate(outsider)
        self.assertEqual(self.client.get(user.photo.url).status_code, 404)

    def test_registration_rejects_invalid_and_oversized_photos(self):
        invalid = SimpleUploadedFile(
            'invalid.png', b'not an image', content_type='image/png'
        )
        invalid_response = self.client.post(
            '/auth/register/',
            self.registration_data('invalid-photo@example.com', invalid),
            format='multipart',
        )
        self.assertEqual(invalid_response.status_code, 400)
        self.assertIn('photo', invalid_response.data)
        self.assertFalse(UserAccount.objects.filter(email='invalid-photo@example.com').exists())

        oversized, _ = self.jpeg_upload(
            'oversized.jpg', size=(500, 300), pad_to=MAX_IMAGE_UPLOAD_SIZE + 1
        )
        oversized_response = self.client.post(
            '/auth/register/',
            self.registration_data('oversized-photo@example.com', oversized),
            format='multipart',
        )
        self.assertEqual(oversized_response.status_code, 400)
        self.assertIn('photo', oversized_response.data)
        self.assertFalse(UserAccount.objects.filter(email='oversized-photo@example.com').exists())

    def test_registration_email_failure_rolls_back_photo_and_file(self):
        photo, _ = self.jpeg_upload(size=(400, 300))
        with patch(
            'apps.user.views.EmailMultiAlternatives.send',
            side_effect=smtplib.SMTPException,
        ):
            response = self.client.post(
                '/auth/register/',
                self.registration_data('photo-rollback@example.com', photo),
                format='multipart',
            )

        self.assertEqual(response.status_code, 503)
        self.assertFalse(UserAccount.objects.filter(email='photo-rollback@example.com').exists())
        self.assertEqual(
            [path for path in self.media_path.rglob('*') if path.is_file()],
            [],
        )
