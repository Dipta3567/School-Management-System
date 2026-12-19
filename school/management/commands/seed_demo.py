"""
python manage.py seed_demo            fill the school with made-up demo data and a demo office account
python manage.py seed_demo --reset    delete everything, then add the demo again
python manage.py seed_demo --empty    delete everything and leave it empty
Add --yes to skip the "are you sure?" question.

The classes, teachers, subjects and first four students are the ones from my
original main.py. Everyone is made up. The marks come from a fixed random seed,
so the demo looks the same every time. Django superusers made with
createsuperuser are never deleted by this command.
"""

import random

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from school import services
from school.models import ClassSubject, Classroom, Mark, School, Student, Subject, Teacher

User = get_user_model()

DEMO_EMAIL = "office@example.com"
DEMO_PASSWORD = "demo1234"

TEACHERS = ["Abul Khan", "Babul Khan", "Kabul Khan", "Rina Akter", "Selina Parvin"]
# Python: Subject("Bangla", abul) and so on, plus two new ones
SUBJECTS = [("Bangla", "Abul Khan"), ("Physics", "Babul Khan"), ("Chemistry", "Kabul Khan"),
            ("Biology", "Kabul Khan"), ("Mathematics", "Rina Akter"), ("English", "Selina Parvin")]
# Python: eight.add_subjects(bangla) and so on, in the same order, plus the new ones
CLASSES = {
    "Eight": ["Bangla", "Physics", "Chemistry", "Mathematics"],
    "Nine": ["Biology", "Chemistry", "Physics", "English"],
    "Ten": ["Chemistry", "Physics", "Bangla", "Biology", "Mathematics"],
}
STUDENTS = {
    "Eight": ["Rahim", "Nadia Islam", "Tanvir Hasan"],
    "Nine": ["Karim", "Hamim", "Sumaiya Akter", "Arif Hossain"],
    "Ten": ["Fahim", "Mitu Rani", "Rakib Uddin"],
}
# Class Ten gets typed marks instead of random ones, so the demo has a fail too.
TEN_MARKS = {
    "Fahim": [80, 91, 74, 100, 88],
    "Mitu Rani": [66, 58, 81, 72, 95],
    "Rakib Uddin": [45, 28, 61, 55, 39],   # 28 in Physics is an F
}


class Command(BaseCommand):
    help = "Fill the school with made-up demo data (or wipe it with --reset / --empty)."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--reset", action="store_true", help="Delete everything, then add the demo.")
        group.add_argument("--empty", action="store_true", help="Delete everything and add nothing.")
        parser.add_argument("--yes", action="store_true", help="Don't ask before deleting.")

    def handle(self, *args, **opts):
        if opts["reset"] or opts["empty"]:
            if not opts["yes"]:
                answer = input("This deletes every class, student, teacher, subject, mark and office account "
                               "(not superusers). Type yes to go on: ")
                if answer.strip().lower() != "yes":
                    raise CommandError("Nothing was deleted.")
            self.wipe()
            if opts["empty"]:
                self.stdout.write(self.style.SUCCESS("Everything is deleted. The school is empty."))
                return
        elif Classroom.objects.exists() or Teacher.objects.exists() or Subject.objects.exists():
            raise CommandError("The school already has data. Use --reset to replace it with the demo.")
        self.fill()
        self.stdout.write(self.style.SUCCESS(
            f"Demo school ready. Sign in as {DEMO_EMAIL} with password {DEMO_PASSWORD}."))

    @transaction.atomic
    def wipe(self):
        Mark.objects.all().delete()
        Student.objects.all().delete()
        ClassSubject.objects.all().delete()
        Classroom.objects.all().delete()
        Subject.objects.all().delete()
        Teacher.objects.all().delete()
        User.objects.filter(is_superuser=False).delete()

    @transaction.atomic
    def fill(self):
        school = School.current()
        school.name, school.address = "Abc", "Dhaka"   # Python: School("Abc", "Dhaka")
        school.save()
        if not User.objects.filter(username=DEMO_EMAIL).exists():
            services.open_account("Office demo", DEMO_EMAIL, DEMO_PASSWORD)

        teachers = {name: Teacher.add(name).obj for name in TEACHERS}
        subjects = {name: Subject.add(name, teachers[t]).obj for name, t in SUBJECTS}
        rooms = {}
        for name, subject_names in CLASSES.items():
            rooms[name] = room = Classroom.add(name).obj
            for s in subject_names:
                room.add_subject(subjects[s])
            for student in STUDENTS[name]:
                room.add_student(student)

        rng = random.Random(2026)   # Python: random marks from 50 to 100
        for name in ("Eight", "Nine"):
            rooms[name].take_semester_final_exam(lambda subject, student: subject.teacher.evaluate_exam(rng))
        ten_subjects = rooms["Ten"].subject_list()
        rooms["Ten"].take_semester_final_exam(
            lambda subject, student: TEN_MARKS[student.name][ten_subjects.index(subject)])
        # Admitted after the exam, so her result waits for marks
        rooms["Nine"].add_student("Farzana Yasmin")
