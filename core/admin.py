from django.contrib import admin
from .models import Profile, Lesson, Participation, Event
for m in (Profile, Lesson, Participation, Event): admin.site.register(m)
