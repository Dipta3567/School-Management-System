"""Shows the tables on Django's built-in admin site (/django-admin/), for looking inside."""

from django.contrib import admin

from .models import ClassSubject, Classroom, Mark, School, Student, Subject, Teacher

admin.site.register(School)


@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    list_display = ("name", "next_roll")


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ("name",)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "teacher")


@admin.register(ClassSubject)
class ClassSubjectAdmin(admin.ModelAdmin):
    list_display = ("classroom", "subject")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("name", "classroom", "roll_number")
    list_filter = ("classroom",)


@admin.register(Mark)
class MarkAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "marks", "grade")
    list_filter = ("subject",)
