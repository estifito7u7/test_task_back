import base64
import binascii
import io
import uuid
import warnings

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers


MAX_IMAGE_UPLOAD_SIZE = 5 * 1024 * 1024
MAX_IMAGE_DIMENSION = 2048
MAX_SOURCE_PIXELS = 40_000_000
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}
FORMAT_EXTENSIONS = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}
FORMAT_CONTENT_TYPES = {
    'JPEG': 'image/jpeg',
    'PNG': 'image/png',
    'WEBP': 'image/webp',
}


def _read_upload(uploaded_file):
    size = getattr(uploaded_file, 'size', None)
    if size is not None and size > MAX_IMAGE_UPLOAD_SIZE:
        raise serializers.ValidationError('La imagen no puede superar los 5 MiB.')

    try:
        uploaded_file.seek(0)
    except (AttributeError, OSError):
        pass
    data = uploaded_file.read(MAX_IMAGE_UPLOAD_SIZE + 1)
    try:
        uploaded_file.seek(0)
    except (AttributeError, OSError):
        pass
    if len(data) > MAX_IMAGE_UPLOAD_SIZE:
        raise serializers.ValidationError('La imagen no puede superar los 5 MiB.')
    return data


def decode_base64_image(value):
    """Decode the legacy project data URL without allowing an oversized allocation."""
    try:
        header, encoded = value.split(';base64,', 1)
    except ValueError as exc:
        raise serializers.ValidationError('Imagen en base64 inválida.') from exc
    if not header.lower().startswith('data:image/'):
        raise serializers.ValidationError('Imagen en base64 inválida.')
    if len(encoded) > ((MAX_IMAGE_UPLOAD_SIZE + 2) // 3) * 4 + 4:
        raise serializers.ValidationError('La imagen no puede superar los 5 MiB.')
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise serializers.ValidationError('Imagen en base64 inválida.') from exc
    if len(decoded) > MAX_IMAGE_UPLOAD_SIZE:
        raise serializers.ValidationError('La imagen no puede superar los 5 MiB.')
    return ContentFile(decoded, name=f'{uuid.uuid4().hex}.upload')


def detect_image_format(uploaded_file):
    """Return Pillow's detected format, or None for a non-image upload."""
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            return image.format
    except (AttributeError, OSError, UnidentifiedImageError, ValueError):
        return None
    finally:
        try:
            uploaded_file.seek(0)
        except (AttributeError, OSError):
            pass


def optimize_image_upload(uploaded_file):
    """Validate image bytes and return a metadata-free, bounded, optimized file."""
    data = _read_upload(uploaded_file)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as candidate:
                image_format = candidate.format
                width, height = candidate.size
                candidate.verify()
        if image_format not in ALLOWED_IMAGE_FORMATS:
            raise serializers.ValidationError('Usa una imagen JPG, PNG o WEBP.')
        if width <= 0 or height <= 0 or width * height > MAX_SOURCE_PIXELS:
            raise serializers.ValidationError('La imagen tiene dimensiones no permitidas.')

        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as source:
                source.load()
                image = ImageOps.exif_transpose(source)
                image.thumbnail(
                    (MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION),
                    Image.Resampling.LANCZOS,
                )
                output = io.BytesIO()
                if image_format == 'JPEG':
                    if image.mode not in ('RGB', 'L'):
                        image = image.convert('RGB')
                    image.save(output, 'JPEG', quality=82, optimize=True, progressive=True)
                elif image_format == 'PNG':
                    if image.mode not in ('1', 'L', 'LA', 'P', 'RGB', 'RGBA'):
                        image = image.convert('RGBA' if 'A' in image.getbands() else 'RGB')
                    image.save(output, 'PNG', optimize=True, compress_level=9)
                else:
                    if image.mode not in ('RGB', 'RGBA', 'L', 'LA'):
                        image = image.convert('RGBA' if 'transparency' in image.info else 'RGB')
                    image.save(output, 'WEBP', quality=82, method=6)
    except serializers.ValidationError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise serializers.ValidationError('La imagen tiene dimensiones no permitidas.')
    except (OSError, UnidentifiedImageError, ValueError, SyntaxError):
        raise serializers.ValidationError('El archivo no contiene una imagen válida.')

    result = ContentFile(
        output.getvalue(),
        name=f'{uuid.uuid4().hex}.{FORMAT_EXTENSIONS[image_format]}',
    )
    result.content_type = FORMAT_CONTENT_TYPES[image_format]
    return result
