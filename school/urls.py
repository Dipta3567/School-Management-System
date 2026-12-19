"""Which web address opens which view."""

from django.urls import path

from . import views

app_name = "school"   # so templates can write {% url 'school:home' %}

urlpatterns = [
    path("", views.home, name="home"),
    path("sign-out/", views.sign_out, name="sign_out"),
    path("overview/", views.dashboard, name="dashboard"),

    path("classes/", views.classes, name="classes"),
    path("classes/<int:pk>/", views.class_detail, name="class_detail"),
    path("classes/<int:pk>/rename/", views.class_edit, name="class_edit"),
    path("classes/<int:pk>/remove/", views.class_delete, name="class_delete"),
    path("classes/<int:pk>/quick-exam/", views.class_exam, name="class_exam"),
    path("classes/<int:pk>/subjects/<int:subject_pk>/remove/", views.class_subject_remove,
         name="class_subject_remove"),

    path("students/", views.students, name="students"),
    path("students/<int:pk>/", views.student_detail, name="student_detail"),
    path("students/<int:pk>/remove/", views.student_delete, name="student_delete"),

    path("teachers/", views.teachers, name="teachers"),
    path("teachers/<int:pk>/rename/", views.teacher_edit, name="teacher_edit"),
    path("teachers/<int:pk>/remove/", views.teacher_delete, name="teacher_delete"),

    path("subjects/", views.subjects, name="subjects"),
    path("subjects/<int:pk>/change/", views.subject_edit, name="subject_edit"),
    path("subjects/<int:pk>/remove/", views.subject_delete, name="subject_delete"),

    path("report/", views.report, name="report"),
    path("report/school-report.txt", views.report_txt, name="report_txt"),
    path("settings/", views.settings_page, name="settings"),
]
