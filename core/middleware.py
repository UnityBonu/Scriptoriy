from datetime import timedelta
from django.db.models import Q
from django.utils import timezone

class Presence:
    """«В сети»: обновляет Profile.last_seen не чаще раза в 10 секунд."""
    def __init__(self, get_response): self.get_response = get_response
    def __call__(self, request):
        u = request.user
        if u.is_authenticated and not request.path.startswith("/static"):
            from .models import Profile
            now = timezone.now()
            Profile.objects.filter(user=u).filter(Q(last_seen__isnull=True) | Q(last_seen__lt=now - timedelta(seconds=10))).update(last_seen=now)
        return self.get_response(request)
