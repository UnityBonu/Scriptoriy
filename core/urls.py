from django.contrib.auth import views as auth
from django.urls import path
from . import views as v
urlpatterns = [
    path("", v.landing, name="landing"), path("home/", v.home, name="home"),
    path("login/<str:role>/", v.login_view, name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("rating/", v.rating, name="rating"), path("certificate/", v.certificate, name="certificate"),
    path("join/", v.join, name="join"), path("join-class/", v.join_class, name="join_class"),
    path("teacher/new/", v.lesson_new, name="lesson_new"),
    path("teacher/lesson/<int:pk>/", v.lesson_live, name="lesson_live"),
    path("teacher/lesson/<int:pk>/report/", v.lesson_report, name="lesson_report"),
    path("lesson/<int:pk>/", v.student_lesson, name="student_lesson"),
    path("api/ping/", v.api_ping), path("api/roster/", v.api_roster), path("api/roster/remove/", v.api_roster_remove),
    path("api/lesson/<int:pk>/state/", v.api_state), path("api/lesson/<int:pk>/ctl/", v.api_ctl),
    path("api/lesson/<int:pk>/sync/", v.api_sync), path("api/lesson/<int:pk>/finish/", v.api_finish),
]
