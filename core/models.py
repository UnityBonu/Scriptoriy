import random, secrets
from django.conf import settings
from django.db import models
from django.utils import timezone

def new_pin():  # нужна старой миграции 0001
    return f"{random.randint(0, 999999):06d}"
def new_secret(): return secrets.token_hex(8)
def new_class_code(): return "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=6))
def starter_files():
    return {"index.html": "", "style.css": "", "script.js": ""}

class Rhythm(models.Model):
    r_keys = models.FloatField(default=0); r_bs = models.FloatField(default=0); r_n = models.FloatField(default=0)
    r_sum = models.FloatField(default=0); r_ss = models.FloatField(default=0)
    class Meta: abstract = True
    def add_rhythm(self, d):
        for k, f in (("keys", "r_keys"), ("bs", "r_bs"), ("n", "r_n"), ("s", "r_sum"), ("ss", "r_ss")):
            v = d.get(k, 0)
            if isinstance(v, (int, float)) and 0 <= v < 1e9: setattr(self, f, getattr(self, f) + v)
    def metrics(self):
        if self.r_n < 30: return None
        m = self.r_sum / self.r_n
        return {"m": m, "sd": max(self.r_ss / self.r_n - m * m, 0) ** .5, "bs": self.r_bs / max(self.r_keys, 1)}

class Profile(Rhythm):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=[("teacher", "Преподаватель"), ("student", "Студент")])
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="class_students")
    class_code = models.CharField(max_length=8, blank=True)
    last_seen = models.DateTimeField(null=True, blank=True)

class Lesson(models.Model):
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField("Название", max_length=120)
    secret = models.CharField(max_length=16, default=new_secret)
    is_active = models.BooleanField(default=True)
    files = models.JSONField(default=starter_files)
    created = models.DateTimeField(auto_now_add=True)
    bc_id = models.PositiveIntegerField(default=0)
    bc_text = models.CharField(max_length=200, blank=True)
    timer_end = models.DateTimeField(null=True, blank=True)
    timer_total = models.PositiveIntegerField(default=0)
    leave_policy = models.CharField(max_length=6, default="reset", choices=[("none", "ничего"), ("warn", "предупреждение"), ("reset", "начать заново")])
    def __str__(self): return self.title

class Participation(Rhythm):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="parts")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    files = models.JSONField(default=dict)
    state = models.CharField(max_length=10, default="idle")
    last_seen = models.DateTimeField(default=timezone.now)
    tab_switches = models.PositiveIntegerField(default=0)
    pastes = models.PositiveIntegerField(default=0)
    suspicious = models.PositiveIntegerField(default=0)
    resets = models.PositiveIntegerField(default=0)
    help_requested = models.BooleanField(default=False)
    finished_at = models.DateTimeField(null=True, blank=True)
    percent = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=0)
    place = models.PositiveIntegerField(null=True, blank=True)
    hand = models.PositiveIntegerField(null=True, blank=True)
    pending = models.BooleanField(default=False)  # преподаватель ещё не выложил код
    class Meta: unique_together = ("lesson", "student")
    def live_status(self):
        if self.finished_at: return "done"
        if (timezone.now() - self.last_seen).total_seconds() > 120: return "offline"
        return self.state

class Event(models.Model):
    part = models.ForeignKey(Participation, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=20)
    detail = models.CharField(max_length=200, blank=True)
    created = models.DateTimeField(auto_now_add=True)
