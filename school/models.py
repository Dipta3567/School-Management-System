"""
The data and the rules. Each model class is a table in MySQL, each object a row.

Python classes -> Django models:
    School     (school.py)     -> School          one row: the school's name and address
    Classroom  (classroom.py)  -> Classroom       + ClassSubject (which subjects a class takes, in order)
    Subject    (subject.py)    -> Subject
    Teacher    (person.py)     -> Teacher
    Student    (person.py)     -> Student         student.marks / subject_grade -> Mark rows
    Person     (person.py)     -> PersonName      an abstract base with the shared `name` field

The grade rules are in grading.py. Actions that can be refused return an
Outcome(ok, message) instead of printing, so the page can show the message.
"""

import random
import re
from dataclasses import dataclass, field

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction

from .grading import (MAX_MARKS, PASS_MARKS, calculate_grade, check_marks, final_grade, format_gpa)

NAME_MAX = 60
QUICK_EXAM_MARKS = (50, 100)   # Python: Teacher.evaluate_exam() -> random.randint(50, 100)


@dataclass
class Outcome:
    """What an action did: ok or not, and a message for the page."""
    ok: bool
    message: str
    obj: object = None


def clean_name(text):
    """Trim, squeeze spaces, drop control characters."""
    text = re.sub(r"[\x00-\x1f\x7f]", "", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()


def _name_taken(model, name, exclude_pk=None):
    """Names are unique without caring about capitals ("eight" = "Eight").
    MySQL's utf8mb4_unicode_ci compares that way already; SQLite doesn't, so check here."""
    qs = model.objects.filter(name__iexact=name)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs.exists()


# ----- School -----------------------------------------------------------------------

class School(models.Model):
    """Python: School(name, address). The Python object also held the teachers and
    classrooms dicts; here those are their own tables, and this row keeps only the
    name and address (which the Python never printed)."""
    name = models.CharField(max_length=100)
    address = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "school"

    def __str__(self):
        return self.name

    @classmethod
    def current(cls):
        """The one school row, made on first use from SCHOOL_NAME / SCHOOL_ADDRESS in .env."""
        school, _ = cls.objects.get_or_create(
            pk=1, defaults={"name": settings.SCHOOL_NAME, "address": settings.SCHOOL_ADDRESS})
        return school


# ----- People -----------------------------------------------------------------------

class PersonName(models.Model):
    """Python: class Person with self.name. abstract = True means no table of its own;
    Teacher and Student each get a `name` column."""
    name = models.CharField(max_length=NAME_MAX)

    class Meta:
        abstract = True

    def __str__(self):
        return self.name


class Teacher(PersonName):
    """Python: class Teacher(Person). A teacher can exist before they teach a subject
    (Python only knew a teacher through School.add_teacher(subject))."""

    class Meta:
        db_table = "teacher"
        ordering = ["name", "id"]

    def evaluate_exam(self, rng=random):
        """Python: Teacher.evaluate_exam(). The quick exam's random mark, 50 to 100."""
        return rng.randint(*QUICK_EXAM_MARKS)

    @classmethod
    def add(cls, name):
        name = clean_name(name)
        if not name:
            return Outcome(False, "Please type the teacher's name.")
        if _name_taken(cls, name):
            return Outcome(False, f"There is already a teacher called {name}. Add an initial to tell them apart.")
        teacher = cls.objects.create(name=name[:NAME_MAX])
        return Outcome(True, f"{teacher.name} added as a teacher.", teacher)

    def rename(self, name):
        name = clean_name(name)
        if not name:
            return Outcome(False, "Please type the teacher's name.")
        if _name_taken(Teacher, name, self.pk):
            return Outcome(False, f"There is already a teacher called {name}.")
        self.name = name[:NAME_MAX]
        self.save(update_fields=["name"])
        return Outcome(True, f"Saved. The teacher is now called {self.name}.")

    def delete_if_free(self):
        names = list(self.subjects.values_list("name", flat=True))
        if names:
            return Outcome(False, f"{self.name} still teaches {', '.join(names)}. "
                                  "Give those subjects another teacher first.")
        name = self.name
        self.delete()
        return Outcome(True, f"{name} was removed from the teachers.")


# ----- Subjects ---------------------------------------------------------------------

class Subject(models.Model):
    """Python: Subject(name, teacher). One teacher per subject for the whole school,
    as in the Python, where every class shared the same Subject object."""
    MAX_MARKS = MAX_MARKS     # Python: self.max_marks = 100
    PASS_MARKS = PASS_MARKS   # Python: self.pass_marks = 33

    name = models.CharField(max_length=NAME_MAX, unique=True)
    teacher = models.ForeignKey(Teacher, on_delete=models.PROTECT, related_name="subjects")

    class Meta:
        db_table = "subject"
        ordering = ["id"]   # the order they were added, like the Python teachers dict

    def __str__(self):
        return self.name

    @classmethod
    def add(cls, name, teacher):
        """Python: Subject("Bangla", abul) then school.add_teacher(bangla)."""
        name = clean_name(name)
        if not name:
            return Outcome(False, "Please type the subject's name.")
        if _name_taken(cls, name):
            # Python: school.teachers[subject.name] = teacher silently replaced the first teacher
            return Outcome(False, f"There is already a subject called {name}.")
        subject = cls.objects.create(name=name[:NAME_MAX], teacher=teacher)
        return Outcome(True, f"{subject.name} added, taught by {teacher.name}.", subject)

    def change(self, name, teacher):
        name = clean_name(name)
        if not name:
            return Outcome(False, "Please type the subject's name.")
        if _name_taken(Subject, name, self.pk):
            return Outcome(False, f"There is already a subject called {name}.")
        self.name, self.teacher = name[:NAME_MAX], teacher
        self.save(update_fields=["name", "teacher"])
        return Outcome(True, f"Saved. {self.name} is taught by {teacher.name}.")

    def delete_if_free(self):
        classes = list(Classroom.objects.filter(class_subjects__subject=self).values_list("name", flat=True))
        if classes:
            return Outcome(False, f"{self.name} is still taken by class {', '.join(classes)}. "
                                  "Take it out of those classes first.")
        name = self.name
        self.delete()
        return Outcome(True, f"{name} was removed from the subjects.")


# ----- Classrooms -------------------------------------------------------------------

class Classroom(models.Model):
    """Python: Classroom(name) with students, subjects and teachers lists.
    students -> Student rows with this classroom; subjects -> ClassSubject rows;
    teachers -> each subject's teacher (no separate list, so no duplicates)."""
    name = models.CharField(max_length=NAME_MAX, unique=True)
    next_roll = models.PositiveIntegerField(default=1)   # roll numbers are never given twice

    class Meta:
        db_table = "classroom"
        ordering = ["id"]   # the order they were added, like school.classrooms

    def __str__(self):
        return self.name

    @classmethod
    def add(cls, name):
        """Python: eight = Classroom("Eight"); school.add_classroom(eight)."""
        name = clean_name(name)
        if not name:
            return Outcome(False, "Please type the class's name.")
        if _name_taken(cls, name):
            # Python: school.classrooms[name] = classroom replaced the first class and its students
            return Outcome(False, f"There is already a class called {name}.")
        classroom = cls.objects.create(name=name[:NAME_MAX])
        return Outcome(True, f"Class {classroom.name} added.", classroom)

    def rename(self, name):
        name = clean_name(name)
        if not name:
            return Outcome(False, "Please type the class's name.")
        if _name_taken(Classroom, name, self.pk):
            return Outcome(False, f"There is already a class called {name}.")
        self.name = name[:NAME_MAX]
        self.save(update_fields=["name"])
        return Outcome(True, f"Saved. The class is now called {self.name}. Roll IDs change with it.")

    def delete_if_empty(self):
        count = self.students.count()
        if count:
            return Outcome(False, f"Class {self.name} still has {count} student{'s' if count != 1 else ''}. "
                                  "Remove them first.")
        name = self.name
        self.delete()
        return Outcome(True, f"Class {name} was removed.")

    # --- students ---

    def student_list(self):
        return self.students.order_by("roll_number")

    @transaction.atomic
    def add_student(self, name):
        """Python: Classroom.add_Student(student) via School.student_admission(student).
        Python made the roll number from len(self.students) + 1, so a number could
        come back after someone left. Here a counter on the class only goes up."""
        name = clean_name(name)
        if not name:
            return Outcome(False, "Please type the student's name.")
        room = Classroom.objects.select_for_update().get(pk=self.pk)   # two admissions at once can't share a number
        student = Student.objects.create(name=name[:NAME_MAX], classroom=room, roll_number=room.next_roll)
        room.next_roll += 1
        room.save(update_fields=["next_roll"])
        self.next_roll = room.next_roll
        return Outcome(True, f"{student.name} admitted to class {room.name} with roll ID {student.roll_id}.", student)

    # --- subjects ---

    def subject_list(self):
        """The class's subjects in the order they were added (Python: self.subjects)."""
        return [cs.subject for cs in self.class_subjects.select_related("subject__teacher").order_by("id")]

    def add_subject(self, subject):
        """Python: Classroom.add_subjects(subject)."""
        if self.class_subjects.filter(subject=subject).exists():
            # Python appended it again, so the exam ran twice and it was listed twice
            return Outcome(False, f"Class {self.name} already takes {subject.name}.")
        ClassSubject.objects.create(classroom=self, subject=subject)
        return Outcome(True, f"{subject.name} added to class {self.name}, taught by {subject.teacher.name}.")

    @transaction.atomic
    def remove_subject(self, subject):
        """New: take a subject out of a class. Its marks for this class's students go too."""
        deleted, _ = self.class_subjects.filter(subject=subject).delete()
        if not deleted:
            return Outcome(False, f"Class {self.name} doesn't take {subject.name}.")
        Mark.objects.filter(student__classroom=self, subject=subject).delete()
        return Outcome(True, f"{subject.name} was taken out of class {self.name}.")

    # --- exams and marks ---

    def marks_count(self, subject=None):
        qs = Mark.objects.filter(student__classroom=self)
        return (qs.filter(subject=subject) if subject else qs).count()

    @transaction.atomic
    def take_semester_final_exam(self, mark_for=None):
        """Python: Classroom.take_semester_final_exam(). Every subject's teacher marks
        every student, then each student's grades are worked out.

        mark_for(subject, student) gives a mark. Left out, it's the Python way:
        subject.teacher.evaluate_exam(), a random 50 to 100 (the "quick exam").
        It replaces marks that were there before, like the Python did; the page asks first.
        All marks are checked before any is saved, so a bad mark changes nothing."""
        subjects = self.subject_list()
        students = list(self.student_list())
        if not subjects:
            return Outcome(False, f"Class {self.name} has no subjects yet. Add subjects first.")
        if not students:
            return Outcome(False, f"Class {self.name} has no students yet.")
        new = []
        for subject in subjects:   # Python: for subject in self.subjects: subject.exam(self.students)
            for student in students:
                mark = mark_for(subject, student) if mark_for else subject.teacher.evaluate_exam()
                try:
                    check_marks(mark)
                except ValueError as e:
                    return Outcome(False, f"{student.name}, {subject.name}: {e} Nothing was saved.")
                new.append((student, subject, int(mark)))
        replaced = self.marks_count()
        for student, subject, mark in new:
            Mark.objects.update_or_create(student=student, subject=subject, defaults={"marks": mark})
        msg = f"Semester final done for class {self.name}: {len(new)} marks given."
        if replaced:
            msg += f" {replaced} earlier mark{'s were' if replaced != 1 else ' was'} replaced."
        return Outcome(True, msg)

    @transaction.atomic
    def save_marks(self, subject, marks_by_student):
        """New: a teacher types the real marks for one subject.
        marks_by_student is {student id: marks or None}. None (an empty box) clears a mark."""
        if not self.class_subjects.filter(subject=subject).exists():
            return Outcome(False, f"Class {self.name} doesn't take {subject.name}.")
        saved = cleared = 0
        for student in self.student_list():
            if student.pk not in marks_by_student:
                continue
            mark = marks_by_student[student.pk]
            if mark is None:
                cleared += Mark.objects.filter(student=student, subject=subject).delete()[0]
            else:
                check_marks(mark)
                Mark.objects.update_or_create(student=student, subject=subject, defaults={"marks": int(mark)})
                saved += 1
        msg = f"{subject.name} marks saved for class {self.name}: {saved} student{'s' if saved != 1 else ''}."
        if cleared:
            msg += f" {cleared} mark{'s' if cleared != 1 else ''} cleared."
        return Outcome(True, msg)

    # --- results ---

    def results(self):
        """Every student's Result, in roll order, with positions (1st, 2nd, ...)
        for the students whose result is ready. Ties share a position."""
        subjects = self.subject_list()
        students = list(self.student_list().prefetch_related("marks__subject"))
        results = [s.result(subjects) for s in students]
        ranked = sorted((r for r in results if r.ready),
                        key=lambda r: (-r.gpa, -r.total, r.student.roll_number))
        previous = None
        for i, r in enumerate(ranked, start=1):
            key = (r.gpa, r.total)
            r.position = previous.position if previous and (previous.gpa, previous.total) == key else i
            previous = r
        return results

    def top_students(self, n=3):
        """The spec's TODO get_top_students(): best GPA first, then most total marks."""
        return sorted((r for r in self.results() if r.ready), key=lambda r: r.position)[:n]


class ClassSubject(models.Model):
    """Which subjects a class takes. One row per (class, subject), so a subject can't
    be added to a class twice. The id keeps the order they were added."""
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="class_subjects")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="class_subjects")

    class Meta:
        db_table = "class_subject"
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["classroom", "subject"], name="one_subject_per_class")]


# ----- Students and marks ---------------------------------------------------------------

@dataclass
class Result:
    """One student's result. Python: what calculate_final_grade() printed."""
    student: "Student"
    lines: list            # [(subject, marks or None, grade or None)] for every subject of the class
    missing: list          # subjects with no mark yet
    failed: list           # subjects graded F
    gpa: object = None     # an exact Fraction, or None
    grade: str = None
    position: int = None
    total: int = 0
    extra: list = field(default_factory=list)

    @property
    def ready(self):
        return self.grade is not None

    @property
    def marked(self):
        return len(self.lines) - len(self.missing)

    @property
    def gpa_text(self):
        return format_gpa(self.gpa)

    @property
    def status(self):
        if self.ready:
            return "failed" if self.grade == "F" else "passed"
        return "pending" if self.lines else "no_subjects"

    def summary(self):
        """The final line, as in the Python: "Rahim Final Grade : A with GPA = 4.33"."""
        if self.ready:
            return f"{self.student.name} Final Grade : {self.grade} with GPA = {self.gpa_text}"
        if not self.lines:
            return f"{self.student.name} Final Grade : no result yet (the class has no subjects)"
        return (f"{self.student.name} Final Grade : no result yet "
                f"(no marks for {', '.join(s.name for s in self.missing)})")


class Student(PersonName):
    """Python: Student(name, classroom). Python's student.id ("Eight--1") is
    roll_id here, because `id` is the row's own number in the database."""
    classroom = models.ForeignKey(Classroom, on_delete=models.PROTECT, related_name="students")
    roll_number = models.PositiveIntegerField()

    class Meta:
        db_table = "student"
        ordering = ["classroom_id", "roll_number"]
        constraints = [models.UniqueConstraint(fields=["classroom", "roll_number"], name="one_roll_per_class")]

    @property
    def roll_id(self):
        """Python: roll_no = f"{self.name}--{len(self.students)+1}" in add_Student."""
        return f"{self.classroom.name}--{self.roll_number}"

    def rename(self, name):
        name = clean_name(name)
        if not name:
            return Outcome(False, "Please type the student's name.")
        self.name = name[:NAME_MAX]
        self.save(update_fields=["name"])
        return Outcome(True, f"Saved. {self.roll_id} is now called {self.name}.")

    def remove(self):
        roll, name = self.roll_id, self.name
        self.delete()   # their marks go too (on_delete=CASCADE)
        return Outcome(True, f"{name} ({roll}) was removed, with their marks. Roll number {roll} won't be given again.")

    def result(self, subjects=None):
        """Python: Student.calculate_final_grade(). Only counts the subjects the class
        takes now, and waits until every one has a mark (Python averaged whatever
        marks there were, and gave F with GPA 0.0 to a student with none)."""
        subjects = self.classroom.subject_list() if subjects is None else subjects
        marks = {m.subject_id: m for m in self.marks.all()}
        lines, missing, failed, total = [], [], [], 0
        for subject in subjects:
            m = marks.get(subject.pk)
            if m is None:
                lines.append((subject, None, None))
                missing.append(subject)
            else:
                lines.append((subject, m.marks, m.grade))
                total += m.marks
                if m.grade == "F":
                    failed.append(subject)
        r = Result(student=self, lines=lines, missing=missing, failed=failed, total=total)
        if lines and not missing:
            r.gpa, r.grade = final_grade(g for _, _, g in lines)
        return r


class Mark(models.Model):
    """Python: student.marks["Bangla"] = 78 and student.subject_grade["Bangla"] = "A".
    One row per (student, subject); the grade is worked out from the marks, so the
    two can never disagree."""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="marks")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="marks")
    marks = models.PositiveSmallIntegerField(validators=[MinValueValidator(0), MaxValueValidator(MAX_MARKS)])

    class Meta:
        db_table = "mark"
        constraints = [models.UniqueConstraint(fields=["student", "subject"], name="one_mark_per_subject")]

    @property
    def grade(self):
        return calculate_grade(self.marks)

    def __str__(self):
        return f"{self.student.name} {self.subject.name} {self.marks} {self.grade}"
