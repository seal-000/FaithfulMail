import hashlib

from django.db import transaction
from django.utils import timezone

from ..models import RewriteRateLimit


DAILY_LIMIT = 100


def consume_rewrite(user_id):
    user_key = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
    with transaction.atomic():
        limit, _ = RewriteRateLimit.objects.select_for_update().get_or_create(
            user_key=user_key, defaults={"day": timezone.now().date()}
        )
        today = timezone.now().date()
        if limit.day != today:
            limit.day = today
            limit.count = 0
        if limit.count >= DAILY_LIMIT:
            return False
        limit.count += 1
        limit.save(update_fields=["day", "count"])
    return True
