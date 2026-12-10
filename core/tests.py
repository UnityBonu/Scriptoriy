from django.contrib.auth.models import User
from django.test import TestCase, override_settings


@override_settings(TEACHER_CODE="secret-123")
class TeacherRegistrationTests(TestCase):
    """Only people who know TEACHER_CODE can create a teacher account."""

    def register(self, **extra):
        data = {"first_name": "Айгуль", "last_name": "Асанова", "password": "pass1234", **extra}
        return self.client.post("/login/teacher/", data)

    def test_wrong_code_is_rejected(self):
        response = self.register(teacher_code="wrong")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Неверный код преподавателя")
        self.assertFalse(User.objects.exists())

    def test_missing_code_is_rejected(self):
        self.register()
        self.assertFalse(User.objects.exists())

    def test_correct_code_creates_teacher(self):
        response = self.register(teacher_code="secret-123")
        self.assertRedirects(response, "/home/", fetch_redirect_response=False)
        self.assertEqual(User.objects.count(), 1)

    def test_existing_teacher_logs_in_without_code(self):
        self.register(teacher_code="secret-123")
        self.client.logout()
        response = self.register()
        self.assertRedirects(response, "/home/", fetch_redirect_response=False)


class StudentRegistrationTests(TestCase):
    def test_student_does_not_need_teacher_code(self):
        response = self.client.post("/login/student/", {"first_name": "Бек", "last_name": "Токтогулов", "password": "pass1234"})
        self.assertRedirects(response, "/home/", fetch_redirect_response=False)
