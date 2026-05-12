import uuid

from django.contrib.auth.models import User
from django.db import models


class File(models.Model):
    SHARE_OPEN = 'open'
    SHARE_PASSWORD = 'password'
    SHARE_TYPE_CHOICES = [
        (SHARE_OPEN, 'Открытая'),
        (SHARE_PASSWORD, 'По паролю'),
    ]

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='files')
    name = models.CharField(max_length=255)
    original_name = models.CharField(max_length=255)
    size = models.BigIntegerField()
    mime_type = models.CharField(max_length=100, default='application/octet-stream')
    minio_key = models.CharField(max_length=512, unique=True)
    share_token = models.UUIDField(default=uuid.uuid4, unique=True, db_index=True)
    is_shared = models.BooleanField(default=False)
    share_type = models.CharField(max_length=10, choices=SHARE_TYPE_CHOICES, default=SHARE_OPEN)
    share_password = models.CharField(max_length=128, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} ({self.owner.username})'
