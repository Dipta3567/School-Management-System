"""
Tests for the School Management web app.   Run:  python manage.py test

Django makes a separate empty test database (test_school_db), runs every test in
it, and deletes it at the end, so your real data is never touched.

Part 1 replays test_data/original-python-outputs.json: what the ORIGINAL Python
classes (school.py, person.py, classroom.py, subject.py) did in 19 scenarios,
recorded after every step, plus the text print(school) printed. The Django app must
end in the same state after every step, except on the steps where the Python was
wrong; FIXED below says what changes there and why. Part 2 checks the rules one by
one, Part 3 opens the pages like a browser would, and Part 4 checks seed_demo.
"""

import copy
import json
import random
import re
from fractions import Fraction
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from . import services
from .grading import calculate_grade, final_grade, format_gpa, grade_to_value, value_to_grade
from .models import ClassSubject, Classroom, Mark, School, Student, Subject, Teacher
from .report import report_text

User = get_user_model()
PY = json.loads((Path(__file__).parent / "test_data" / "original-python-outputs.json").read_text())
PASSWORD = "Practice-pass-42"


# ===== Part 1: replaying the original program ========================================

def py_gpa_text(text):
    """Python printed "GPA = 4.333333333333333"; the app prints "GPA = 4.33"."""
    return re.sub(r"GPA = (-?[\d.]+)", lambda m: "GPA = " + format_gpa(Fraction(m.group(1)).limit_denominator(1000)), text)


def snapshot(with_results):
    """The Django app's state, in the same shape as the recording."""
    rooms = list(Classroom.objects.all())
    snap = {
        "classrooms": [r.name for r in rooms],
        "students": {r.name: [[s.roll_id, s.name] for s in r.student_list()] for r in rooms},
        "subjects": {r.name: [[s.name, s.teacher.name] for s in r.subject_list()] for r in rooms},
        "teachers": [[s.name, s.teacher.name] for s in Subject.objects.select_related("teacher")],
        "marks": {},
    }
    for r in rooms:
        rows = []
        for s in r.student_list():
            marks = {m.subject.name: [m.marks, m.grade] for m in s.marks.select_related("subject").order_by("id")}
            rows.append([s.roll_id, s.name, marks])
        snap["marks"][r.name] = rows
    if with_results:
        snap["results"] = {r.name: [[x.student.roll_id, x.student.name, x.grade] for x in r.results()] for r in rooms}
    return snap


# --- what changes on the FIXED steps ---

def set_result(names, grade=None):
    """These students' final grade is `grade` (None = no result yet)."""
    def patch(state):
        for rows in state["results"].values():
            for row in rows:
                if row[1] in names:
                    row[2] = grade
        return state
    return patch


def same_as_before(state, before):
    """The app refused the step, so nothing changed."""
    return copy.deepcopy(before)


def only_first(name):
    """A student who was admitted twice is in the class once, with the first roll number."""
    def patch(state):
        for key in ("students", "marks", "results"):
            for room, rows in state.get(key, {}).items():
                seen, keep = set(), []
                for row in rows:
                    if row[1] not in seen:
                        seen.add(row[1])
                        keep.append(row)
                for i, row in enumerate(keep, start=1):
                    row[0] = f"{room}--{i}"
                rows[:] = keep
        return state
    return patch


def no_duplicate_subjects(state):
    for room, rows in state["subjects"].items():
        seen, keep = set(), []
        for row in rows:
            if row[0] not in seen:
                seen.add(row[0])
                keep.append(row)
        rows[:] = keep
    return state


def chain(*patches):
    def patch(state, before):
        for p in patches:
            state = p(state, before) if p is same_as_before else p(state)
        return state
    return patch


def no_marks(state):
    for rows in state["marks"].values():
        for row in rows:
            row[2] = {}
    return state


def line(name, new):
    """In the report text, this student's final line reads `new` instead."""
    return (re.compile(rf"^{re.escape(name)} Final Grade : .*$", re.M), f"{name} Final Grade : {new}")


# scenario -> {step number: (why, patch for the state, text changes or None to skip the text)}
FIXED = {
    "student admitted after the exam": {
        12: ("A student with no marks got 'F with GPA = 0.0'. Now: no result yet.",
             set_result({"Fahim"}), [line("Fahim", "no result yet (no marks for Bangla, Physics)")]),
    },
    "subject added after the exam": {
        14: ("GPA quietly left out the new subject. Now the result waits for its marks.",
             set_result({"Rahim", "Karim"}),
             [line("Rahim", "no result yet (no marks for Biology)"),
              line("Karim", "no result yet (no marks for Biology)")]),
    },
    "same student admitted twice": {
        10: ("The same student went into the class twice, and both got roll Eight--3.",
             same_as_before, None),
        11: ("(follows from step 10) one Rahim, roll Eight--1", only_first("Rahim"), None),
        12: ("(follows from step 10) one Rahim, roll Eight--1", only_first("Rahim"), None),
    },
    "same subject added to a class twice": {
        10: ("Bangla went into class Eight twice.", same_as_before, None),
        11: ("(follows from step 10) Bangla is listed once", no_duplicate_subjects, None),
        12: ("(follows from step 10) Bangla is listed once", no_duplicate_subjects,
             [(re.compile(r"Bangla - Abul Khan\nPhysics - Babul Khan\nBangla - Abul Khan\n"),
               "Bangla - Abul Khan\nPhysics - Babul Khan\n")]),
    },
    "class not added to the school": {
        10: ("A class not added to the school made admission crash (KeyError). Every class belongs to the school now.",
             lambda s: dict(s, classrooms=s["classrooms"] + ["Nine"], students=dict(s["students"], Nine=[]),
                            subjects=dict(s["subjects"], Nine=[]), marks=dict(s["marks"], Nine=[])), None),
        11: ("(follows from step 10) Hamim is admitted to Nine",
             lambda s: dict(s, classrooms=s["classrooms"] + ["Nine"],
                            students=dict(s["students"], Nine=[["Nine--1", "Hamim"]]),
                            subjects=dict(s["subjects"], Nine=[]), marks=dict(s["marks"], Nine=[["Nine--1", "Hamim", {}]])),
             None),
        12: ("(follows from step 10) Hamim is in the report, with no result yet",
             lambda s: dict(set_result({"Rahim", "Karim"})(s), classrooms=s["classrooms"] + ["Nine"],
                            students=dict(s["students"], Nine=[["Nine--1", "Hamim"]]),
                            subjects=dict(s["subjects"], Nine=[]), marks=dict(s["marks"], Nine=[["Nine--1", "Hamim", {}]]),
                            results=dict(s["results"], Nine=[["Nine--1", "Hamim", None]])),
             None),
    },
    "two classes with the same name": {
        3: ("A second class called Eight replaced the first, and Rahim vanished from the school.",
            same_as_before, None),
        4: ("(follows from step 3) Karim joins the one class Eight as Eight--2",
            lambda s: dict(s, students={"Eight": [["Eight--1", "Rahim"], ["Eight--2", "Karim"]]},
                           marks={"Eight": [["Eight--1", "Rahim", {}], ["Eight--2", "Karim", {}]]}), None),
        5: ("(follows from step 3) both are in the report, with no result yet (no subjects)",
            lambda s: dict(s, students={"Eight": [["Eight--1", "Rahim"], ["Eight--2", "Karim"]]},
                           marks={"Eight": [["Eight--1", "Rahim", {}], ["Eight--2", "Karim", {}]]},
                           results={"Eight": [["Eight--1", "Rahim", None], ["Eight--2", "Karim", None]]}), None),
    },
    "two subjects with the same name": {
        6: ("A second subject called Physics replaced the first one's teacher in the teacher list, "
            "so the list said Babul Khan while class Eight said Abul Khan.", same_as_before, None),
        7: ("(follows from step 6) the teacher list still says Abul Khan",
            lambda s: dict(s, teachers=[["Physics", "Abul Khan"]]), None),
        8: ("(follows from step 6) class Nine gets the one Physics, taught by Abul Khan",
            lambda s: dict(s, teachers=[["Physics", "Abul Khan"]],
                           subjects={"Eight": [["Physics", "Abul Khan"]], "Nine": [["Physics", "Abul Khan"]]}), None),
        9: ("(follows from step 6)",
            lambda s: dict(s, teachers=[["Physics", "Abul Khan"]],
                           subjects={"Eight": [["Physics", "Abul Khan"]], "Nine": [["Physics", "Abul Khan"]]}), None),
        10: ("(follows from step 6) and Rahim has no Physics mark, so no result yet",
             lambda s: dict(set_result({"Rahim"})(s), teachers=[["Physics", "Abul Khan"]],
                            subjects={"Eight": [["Physics", "Abul Khan"]], "Nine": [["Physics", "Abul Khan"]]}), None),
    },
    "one teacher, two subjects": {
        18: ("No exam was taken, yet everyone got 'F with GPA = 0.0'. Now: no result yet.",
             set_result({"Rahim", "Karim", "Fahim", "Hamim"}),
             [line("Rahim", "no result yet (no marks for Bangla, Chemistry, Biology)"),
              line("Karim", "no result yet (the class has no subjects)"),
              line("Hamim", "no result yet (the class has no subjects)"),
              line("Fahim", "no result yet (the class has no subjects)")]),
    },
    "typed marks with fails": {
        11: ("Karim failed Bangla (20) but the average of F and A+ gave him a C. An F in any subject means F now.",
             set_result({"Karim"}, "F"), [line("Karim", "F with GPA = 0.00")]),
    },
    "marks out of range": {
        10: ("Marks of 105 and -5 were taken and graded F. Now the exam is refused and nothing is saved.",
             no_marks, None),
        11: ("(follows from step 10) no marks, so no results yet",
             lambda s: set_result({"Rahim", "Karim"})(no_marks(s)), None),
    },
    "class with no subjects": {
        4: ("A class with no subjects gave 'F with GPA = 0.0'. Now: no result yet.",
            set_result({"Rahim"}), [line("Rahim", "no result yet (the class has no subjects)")]),
    },
}


class ReplayOriginalPython(TestCase):
    """Do every recorded step on the Django app and compare with the Python."""

    def run_scenario(self, name, steps):
        fixed = FIXED.get(name, {})
        classes, teachers, subjects, students = {}, {}, {}, []
        before = None
        for i, step in enumerate(steps):
            op = step["op"]
            kind = op[0]
            with self.subTest(scenario=name, step=i, op=op):
                if kind == "school":
                    school = School.current()
                    school.name, school.address = op[1], op[2]
                    school.save()
                elif kind == "class":
                    key = op[1] + (f"#{op[2]}" if len(op) > 2 else "")
                    out = Classroom.add(op[1])
                    classes[key] = out.obj or Classroom.objects.get(name__iexact=op[1])
                elif kind == "teacher":
                    teachers[op[1]] = Teacher.add(op[1]).obj
                elif kind == "subject":
                    key = op[1] + (f"#{op[3]}" if len(op) > 3 else "")
                    out = Subject.add(op[1], teachers[op[2]])
                    subjects[key] = out.obj or Subject.objects.get(name__iexact=op[1])
                elif kind == "admit":
                    students.append(classes[op[2]].add_student(op[1]).obj)
                elif kind == "readmit":
                    pass   # one record can't be admitted twice; nothing to do
                elif kind == "class_subject":
                    classes[op[1]].refresh_from_db()
                    classes[op[1]].add_subject(subjects[op[2]])
                elif kind == "exam":
                    # The same marks the Python gave, looked up by student and subject
                    given = {(row[1], subj): m for row in step["state"]["marks"][op[1].split("#")[0]]
                             for subj, (m, _) in row[2].items()}
                    classes[op[1]].take_semester_final_exam(lambda subject, student: given[(student.name, subject.name)])

                got = snapshot(with_results=kind == "report")
                expected = copy.deepcopy(step["state"])
                why, patch, text_changes = fixed.get(i, (None, None, []))
                if patch is same_as_before:
                    expected = copy.deepcopy(before)
                    if kind == "report":
                        expected["results"] = got.get("results")
                elif patch is not None:
                    expected = patch(expected)
                self.assertEqual(got, expected, why or "should match the original Python")

                if kind == "report" and text_changes is not None:
                    want = py_gpa_text(step["output"])
                    for pattern, new in text_changes:
                        want, n = pattern.subn(new, want)
                        self.assertTrue(n, f"text change {pattern.pattern!r} found nothing to change")
                    mine = report_text()
                    self.assertTrue(mine.startswith("School : "))
                    self.assertEqual(mine.split("\n", 1)[1], want)
                before = got

    def test_every_scenario(self):
        for name, steps in PY["scenarios"].items():
            Mark.objects.all().delete()
            Student.objects.all().delete()
            ClassSubject.objects.all().delete()
            Classroom.objects.all().delete()
            Subject.objects.all().delete()
            Teacher.objects.all().delete()
            self.run_scenario(name, steps)

    def test_main_py_report_matches_exactly(self):
        """main.py as the user wrote it: the whole printed report, line for line."""
        steps = PY["scenarios"]["main.py, seed 1"]
        self.run_scenario("main.py, seed 1", steps)
        self.assertIn("Fahim Final Grade : A with GPA = 4.75", report_text())

    def test_fixed_steps_really_differ(self):
        """Every FIXED step is one where the app does NOT do what the Python did."""
        for name, steps_fixed in FIXED.items():
            for i in steps_fixed:
                self.assertLess(i, len(PY["scenarios"][name]), f"{name} has no step {i}")

    def test_calculate_grade(self):
        """Python: School.calculate_grade for every mark from 0 to 100 (and a few halves)."""
        for marks, grade in PY["calculate_grade"].items():
            m = float(marks)
            if 0 <= m <= 100:
                self.assertEqual(calculate_grade(m), grade, marks)
            else:
                # FIXED: Python graded -5 and 105 as F
                with self.assertRaises(ValueError):
                    calculate_grade(m)

    def test_grade_values(self):
        for grade, value in PY["grade_to_value"].items():
            self.assertEqual(float(grade_to_value(grade)), value)
        for value, grade in PY["value_to_grade"].items():
            v = Fraction(value)
            if 0 <= v <= 5:
                self.assertEqual(value_to_grade(v), grade, value)
            else:
                # FIXED: Python returned the text 'Invalid Value!!' as a grade
                self.assertEqual(grade, "Invalid Value!!\n")
                with self.assertRaises(ValueError):
                    value_to_grade(v)

    def test_final_grade(self):
        """Python: Student.calculate_final_grade for a few sets of subject grades."""
        for grades, printed, py_grade in PY["final_grade"]:
            gpa, grade = final_grade(grades)
            if not grades:
                self.assertEqual((gpa, grade), (None, None))      # FIXED: Python said F with GPA 0.0
            elif "F" in grades and py_grade != "F":
                self.assertEqual((gpa, grade), (0, "F"))          # FIXED: an F can't be averaged away
            else:
                self.assertEqual(grade, py_grade)
                self.assertEqual(f"X Final Grade : {grade} with GPA = {format_gpa(gpa)}\n", py_gpa_text(printed))


# ===== Part 2: the rules ================================================================

class SchoolSetup(TestCase):
    def setUp(self):
        self.abul = Teacher.add("Abul Khan").obj
        self.babul = Teacher.add("Babul Khan").obj
        self.bangla = Subject.add("Bangla", self.abul).obj
        self.physics = Subject.add("Physics", self.babul).obj
        self.eight = Classroom.add("Eight").obj
        self.eight.add_subject(self.bangla)
        self.eight.add_subject(self.physics)
        self.rahim = self.eight.add_student("Rahim").obj
        self.karim = self.eight.add_student("Karim").obj

    def marks(self, table):
        """table: {(student, subject): marks}"""
        return lambda subject, student: table[(student.name, subject.name)]


class RuleTests(SchoolSetup):
    def test_roll_ids_like_the_python(self):
        self.assertEqual([s.roll_id for s in self.eight.student_list()], ["Eight--1", "Eight--2"])

    def test_roll_numbers_are_never_given_twice(self):
        self.karim.remove()
        fahim = self.eight.add_student("Fahim").obj
        self.assertEqual(fahim.roll_id, "Eight--3")   # Python's len()+1 would give Eight--2 again

    def test_renaming_a_class_changes_roll_ids(self):
        self.eight.rename("Class 8")
        self.rahim.refresh_from_db()
        self.assertEqual(self.rahim.roll_id, "Class 8--1")

    def test_names_are_unique_whatever_the_capitals(self):
        self.assertFalse(Classroom.add("eight").ok)
        self.assertFalse(Subject.add("BANGLA", self.babul).ok)
        self.assertFalse(Teacher.add("abul khan").ok)
        self.assertFalse(self.eight.rename(" ").ok)
        self.assertFalse(Classroom.add("   ").ok)

    def test_a_subject_goes_into_a_class_once(self):
        self.assertFalse(self.eight.add_subject(self.bangla).ok)
        self.assertEqual(len(self.eight.subject_list()), 2)

    def test_quick_exam_gives_50_to_100(self):
        out = self.eight.take_semester_final_exam()
        self.assertTrue(out.ok)
        marks = list(Mark.objects.values_list("marks", flat=True))
        self.assertEqual(len(marks), 4)
        self.assertTrue(all(50 <= m <= 100 for m in marks))

    def test_quick_exam_says_what_it_replaced(self):
        self.eight.take_semester_final_exam()
        out = self.eight.take_semester_final_exam()
        self.assertIn("4 earlier marks were replaced", out.message)
        self.assertEqual(Mark.objects.count(), 4)

    def test_a_bad_mark_saves_nothing(self):
        out = self.eight.take_semester_final_exam(self.marks({("Rahim", "Bangla"): 90, ("Karim", "Bangla"): 101,
                                                              ("Rahim", "Physics"): 90, ("Karim", "Physics"): 90}))
        self.assertFalse(out.ok)
        self.assertEqual(Mark.objects.count(), 0)

    def test_exam_needs_subjects_and_students(self):
        nine = Classroom.add("Nine").obj
        self.assertIn("no subjects", nine.take_semester_final_exam().message)
        nine.add_subject(self.bangla)
        self.assertIn("no students", nine.take_semester_final_exam().message)

    def test_save_marks_sets_and_clears(self):
        self.eight.save_marks(self.bangla, {self.rahim.pk: 78, self.karim.pk: 32})
        self.assertEqual(Mark.objects.get(student=self.karim, subject=self.bangla).grade, "F")
        out = self.eight.save_marks(self.bangla, {self.rahim.pk: None, self.karim.pk: 40})
        self.assertIn("1 mark cleared", out.message)
        self.assertFalse(Mark.objects.filter(student=self.rahim).exists())
        self.assertEqual(Mark.objects.get(student=self.karim).marks, 40)

    def test_save_marks_only_for_the_class_subjects(self):
        chem = Subject.add("Chemistry", self.abul).obj
        self.assertFalse(self.eight.save_marks(chem, {self.rahim.pk: 50}).ok)

    def test_result_waits_for_every_subject(self):
        self.eight.save_marks(self.bangla, {self.rahim.pk: 85})
        r = self.rahim.result()
        self.assertFalse(r.ready)
        self.assertEqual([s.name for s in r.missing], ["Physics"])
        self.eight.save_marks(self.physics, {self.rahim.pk: 72})
        r = self.rahim.result()
        self.assertEqual((r.grade, r.gpa_text, r.total), ("A", "4.50", 157))

    def test_any_f_means_f(self):
        self.eight.save_marks(self.bangla, {self.rahim.pk: 100})
        self.eight.save_marks(self.physics, {self.rahim.pk: 32})
        r = self.rahim.result()
        self.assertEqual((r.grade, r.gpa_text, [s.name for s in r.failed]), ("F", "0.00", ["Physics"]))

    def test_pass_line_is_33(self):
        self.assertEqual(calculate_grade(33), "D")
        self.assertEqual(calculate_grade(32), "F")

    def test_positions_and_ties(self):
        fahim = self.eight.add_student("Fahim").obj
        table = {("Rahim", "Bangla"): 80, ("Rahim", "Physics"): 70,
                 ("Karim", "Bangla"): 70, ("Karim", "Physics"): 80,
                 ("Fahim", "Bangla"): 90, ("Fahim", "Physics"): 90}
        self.eight.take_semester_final_exam(self.marks(table))
        got = {r.student.name: r.position for r in self.eight.results()}
        self.assertEqual(got, {"Fahim": 1, "Rahim": 2, "Karim": 2})   # same GPA and total share 2nd
        self.assertEqual([r.student.name for r in self.eight.top_students(1)], ["Fahim"])
        self.assertEqual(fahim.result().grade, "A+")

    def test_removing_a_subject_from_a_class_deletes_its_marks_there_only(self):
        nine = Classroom.add("Nine").obj
        nine.add_subject(self.bangla)
        hamim = nine.add_student("Hamim").obj
        nine.save_marks(self.bangla, {hamim.pk: 60})
        self.eight.save_marks(self.bangla, {self.rahim.pk: 60})
        self.assertTrue(self.eight.remove_subject(self.bangla).ok)
        self.assertFalse(Mark.objects.filter(student=self.rahim, subject=self.bangla).exists())
        self.assertTrue(Mark.objects.filter(student=hamim, subject=self.bangla).exists())

    def test_cannot_remove_what_is_in_use(self):
        self.assertFalse(self.abul.delete_if_free().ok)        # teaches Bangla
        self.assertFalse(self.bangla.delete_if_free().ok)      # class Eight takes it
        self.assertFalse(self.eight.delete_if_empty().ok)      # has students
        self.eight.remove_subject(self.bangla)
        self.assertTrue(self.bangla.delete_if_free().ok)
        self.assertTrue(self.abul.delete_if_free().ok)

    def test_changing_a_subjects_teacher(self):
        self.bangla.change("Bangla", self.babul)
        self.assertEqual(self.eight.subject_list()[0].teacher, self.babul)

    def test_removing_a_student_removes_their_marks(self):
        self.eight.take_semester_final_exam()
        self.karim.remove()
        self.assertEqual(Mark.objects.count(), 2)

    def test_format_gpa(self):
        self.assertEqual(format_gpa(Fraction(13, 3)), "4.33")
        self.assertEqual(format_gpa(Fraction(11, 3)), "3.67")
        self.assertEqual(format_gpa(Fraction(33, 8)), "4.13")
        self.assertEqual(format_gpa(5), "5.00")

    def test_report_header_without_an_address(self):
        """Bug: an empty address gave "School : Abc, " with a dangling comma."""
        school = School.current()
        school.address = ""
        school.save()
        self.assertTrue(report_text().startswith(f"School : {school.name}\n"))

    def test_quick_exam_uses_the_teachers_evaluate_exam(self):
        rng = random.Random(1)
        self.assertTrue(all(50 <= self.abul.evaluate_exam(rng) <= 100 for _ in range(200)))


# ===== Part 3: the pages ================================================================

class PageTests(SchoolSetup):
    def setUp(self):
        super().setUp()
        cache.clear()
        services.open_account("Office", "office@test.example", PASSWORD)
        self.client.post(reverse("school:home"), {"email": "office@test.example", "password": PASSWORD})

    def test_every_page_opens(self):
        self.eight.take_semester_final_exam()
        urls = [reverse("school:dashboard"), reverse("school:classes"), reverse("school:students"),
                reverse("school:teachers"), reverse("school:subjects"), reverse("school:report"),
                reverse("school:settings"), reverse("school:student_detail", args=[self.rahim.pk]),
                reverse("school:class_edit", args=[self.eight.pk]), reverse("school:class_delete", args=[self.eight.pk]),
                reverse("school:class_exam", args=[self.eight.pk]),
                reverse("school:class_subject_remove", args=[self.eight.pk, self.bangla.pk]),
                reverse("school:student_delete", args=[self.rahim.pk]),
                reverse("school:teacher_edit", args=[self.abul.pk]), reverse("school:teacher_delete", args=[self.abul.pk]),
                reverse("school:subject_edit", args=[self.bangla.pk]), reverse("school:subject_delete", args=[self.bangla.pk])]
        urls += [reverse("school:class_detail", args=[self.eight.pk]) + f"?tab={t}"
                 for t in ("students", "subjects", "marks", "results")]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_pages_need_sign_in(self):
        c = Client()
        for name in ("dashboard", "classes", "students", "teachers", "subjects", "report", "report_txt", "settings"):
            self.assertRedirects(c.get(reverse(f"school:{name}")), reverse("school:home"))

    def test_add_class_teacher_subject_and_admit(self):
        self.client.post(reverse("school:classes"), {"name": "Nine"})
        nine = Classroom.objects.get(name="Nine")
        self.client.post(reverse("school:teachers"), {"name": "Kabul Khan"})
        kabul = Teacher.objects.get(name="Kabul Khan")
        self.client.post(reverse("school:subjects"), {"name": "Biology", "teacher": kabul.pk})
        bio = Subject.objects.get(name="Biology")
        url = reverse("school:class_detail", args=[nine.pk])
        self.client.post(url + "?tab=subjects", {"action": "add_subject", "subject": bio.pk})
        self.client.post(url, {"action": "admit", "name": "Hamim"})
        self.client.post(reverse("school:students"), {"name": "Karim", "classroom": nine.pk})
        self.assertEqual([s.roll_id for s in nine.student_list()], ["Nine--1", "Nine--2"])
        self.assertEqual([s.name for s in nine.subject_list()], ["Biology"])

    def test_duplicate_class_shows_an_error(self):
        r = self.client.post(reverse("school:classes"), {"name": "EIGHT"})
        self.assertContains(r, "There is already a class called EIGHT.")
        self.assertEqual(Classroom.objects.count(), 1)

    def test_marks_sheet(self):
        url = reverse("school:class_detail", args=[self.eight.pk])
        r = self.client.post(url, {"action": "save_marks", "subject": self.bangla.pk,
                                   f"m{self.rahim.pk}": "105", f"m{self.karim.pk}": "abc"})
        self.assertContains(r, "From 0 to 100.")
        self.assertContains(r, "A whole number, please.")
        self.assertEqual(Mark.objects.count(), 0)
        r = self.client.post(url, {"action": "save_marks", "subject": self.bangla.pk,
                                   f"m{self.rahim.pk}": "88", f"m{self.karim.pk}": ""}, follow=True)
        self.assertContains(r, "Bangla marks saved for class Eight: 1 student.")
        self.assertEqual(Mark.objects.get().marks, 88)

    def test_marks_sheet_for_a_subject_no_longer_in_the_class_saves_nothing(self):
        """Bug: if the sheet's subject was taken out of the class while the page was open,
        the marks were saved as the class's FIRST subject instead (here Bangla)."""
        self.eight.save_marks(self.bangla, {self.rahim.pk: 90, self.karim.pk: 85})
        url = reverse("school:class_detail", args=[self.eight.pk]) + f"?tab=marks&subject={self.physics.pk}"
        self.eight.remove_subject(self.physics)   # someone else takes Physics out meanwhile
        r = self.client.post(url, {"action": "save_marks", "subject": self.physics.pk,
                                   f"m{self.rahim.pk}": "10", f"m{self.karim.pk}": "20"}, follow=True)
        self.assertContains(r, "doesn&#x27;t take that subject any more")
        self.assertEqual(sorted(Mark.objects.filter(subject=self.bangla).values_list("marks", flat=True)), [85, 90])

    def test_marks_sheet_keeps_marks_of_students_not_on_the_sheet(self):
        """Bug: a student admitted after the sheet was opened had no box on it, and saving
        the sheet deleted that student's mark."""
        url = reverse("school:class_detail", args=[self.eight.pk])
        fahim = self.eight.add_student("Fahim").obj
        self.eight.save_marks(self.bangla, {fahim.pk: 77})
        self.client.post(url, {"action": "save_marks", "subject": self.bangla.pk,
                               f"m{self.rahim.pk}": "88", f"m{self.karim.pk}": "66"})
        self.assertEqual(Mark.objects.get(student=fahim, subject=self.bangla).marks, 77)
        self.assertEqual(Mark.objects.get(student=self.rahim, subject=self.bangla).marks, 88)

    def test_quick_exam_asks_first(self):
        url = reverse("school:class_exam", args=[self.eight.pk])
        r = self.client.get(url)
        self.assertContains(r, "Give random marks")
        self.assertEqual(Mark.objects.count(), 0)
        r = self.client.post(url, follow=True)
        self.assertContains(r, "Semester final done for class Eight: 4 marks given.")
        self.assertContains(self.client.get(url), "4 marks already entered will be replaced")

    def test_results_tab_and_report(self):
        table = {("Rahim", "Bangla"): 80, ("Rahim", "Physics"): 70, ("Karim", "Bangla"): 20, ("Karim", "Physics"): 99}
        self.eight.take_semester_final_exam(lambda subject, student: table[(student.name, subject.name)])
        r = self.client.get(reverse("school:class_detail", args=[self.eight.pk]) + "?tab=results")
        self.assertContains(r, "4.50")
        self.assertContains(r, "failed Bangla")
        txt = self.client.get(reverse("school:report_txt"))
        self.assertEqual(txt["Content-Type"], "text/plain; charset=utf-8")
        body = txt.content.decode()
        self.assertIn("Rahim Final Grade : A with GPA = 4.50", body)
        self.assertIn("Karim Final Grade : F with GPA = 0.00", body)

    def test_remove_subject_from_class(self):
        self.eight.take_semester_final_exam()
        url = reverse("school:class_subject_remove", args=[self.eight.pk, self.bangla.pk])
        self.assertContains(self.client.get(url), "The 2 Bangla marks of this class will be deleted too.")
        self.client.post(url)
        self.assertEqual([s.name for s in self.eight.subject_list()], ["Physics"])

    def test_blocked_removals_show_why(self):
        self.assertContains(self.client.get(reverse("school:teacher_delete", args=[self.abul.pk])),
                            "Abul Khan teaches Bangla.")
        r = self.client.post(reverse("school:class_delete", args=[self.eight.pk]), follow=True)
        self.assertContains(r, "Class Eight still has 2 students.")
        self.assertTrue(Classroom.objects.filter(pk=self.eight.pk).exists())

    def test_student_rename_and_remove(self):
        url = reverse("school:student_detail", args=[self.rahim.pk])
        self.client.post(url, {"name": "Rahim Uddin"})
        self.rahim.refresh_from_db()
        self.assertEqual(self.rahim.name, "Rahim Uddin")
        self.client.post(reverse("school:student_delete", args=[self.rahim.pk]))
        self.assertFalse(Student.objects.filter(pk=self.rahim.pk).exists())

    def test_names_are_shown_as_plain_text(self):
        self.eight.add_student("<script>alert(1)</script>")
        r = self.client.get(reverse("school:class_detail", args=[self.eight.pk]))
        self.assertNotContains(r, "<script>alert(1)</script>")
        self.assertContains(r, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_forms_need_the_csrf_token(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(User.objects.get(username="office@test.example"))
        r = c.post(reverse("school:classes"), {"name": "Nine"})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Classroom.objects.filter(name="Nine").exists())

    def test_settings(self):
        url = reverse("school:settings")
        self.client.post(url, {"action": "school", "name": "Green Valley High School", "address": "Chattogram"})
        self.assertEqual(School.current().name, "Green Valley High School")
        self.assertContains(self.client.get(reverse("school:dashboard")), "Green Valley High School")
        r = self.client.post(url, {"action": "account", "name": "Second", "email": "OFFICE@test.example",
                                   "password1": PASSWORD, "password2": PASSWORD})
        self.assertContains(r, "There is already an account with this email.")
        self.client.post(url, {"action": "account", "name": "Second", "email": "second@test.example",
                               "password1": PASSWORD, "password2": PASSWORD})
        self.assertTrue(User.objects.filter(username="second@test.example").exists())

    def test_sign_out(self):
        self.client.post(reverse("school:sign_out"))
        self.assertRedirects(self.client.get(reverse("school:dashboard")), reverse("school:home"))


class SignInTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_first_account(self):
        r = self.client.get(reverse("school:home"))
        self.assertContains(r, "Make the first office account")
        r = self.client.post(reverse("school:home"), {"name": "Office", "email": "a@test.example",
                                                      "password1": "12345678", "password2": "12345678"})
        self.assertContains(r, "This password is entirely numeric.")
        r = self.client.post(reverse("school:home"), {"name": "Office", "email": "a@test.example",
                                                      "password1": PASSWORD, "password2": PASSWORD}, follow=True)
        self.assertContains(r, "Your office account is ready.")
        self.assertNotEqual(User.objects.get().password, PASSWORD)   # only a hash is stored
        self.client.post(reverse("school:sign_out"))
        self.assertContains(self.client.get(reverse("school:home")), "Office sign in")

    def test_three_wrong_tries_then_a_wait(self):
        services.open_account("Office", "a@test.example", PASSWORD)
        url = reverse("school:home")
        for left in ("2 tries", "1 try"):
            self.assertContains(self.client.post(url, {"email": "a@test.example", "password": "nope"}), left)
        self.assertContains(self.client.post(url, {"email": "a@test.example", "password": "nope"}), "Please wait")
        r = self.client.post(url, {"email": "a@test.example", "password": PASSWORD})
        self.assertContains(r, "Please wait")
        cache.clear()
        r = self.client.post(url, {"email": "A@TEST.example", "password": PASSWORD})
        self.assertRedirects(r, reverse("school:dashboard"))


# ===== Part 4: seed_demo =================================================================

class SeedDemoTests(TestCase):
    def test_seed_reset_and_empty(self):
        out = StringIO()
        call_command("seed_demo", stdout=out)
        self.assertIn("office@example.com", out.getvalue())
        self.assertEqual(Classroom.objects.count(), 3)
        self.assertEqual(Student.objects.count(), 11)
        ten = Classroom.objects.get(name="Ten")
        self.assertEqual({r.student.name: r.grade for r in ten.results()},
                         {"Fahim": "A", "Mitu Rani": "A", "Rakib Uddin": "F"})
        farzana = Student.objects.get(name="Farzana Yasmin")
        self.assertFalse(farzana.result().ready)
        c = Client()
        self.assertEqual(c.post(reverse("school:home"), {"email": "office@example.com", "password": "demo1234"}).status_code, 302)
        self.assertEqual(c.get(reverse("school:report")).status_code, 200)

        first = {s.roll_id: [m.marks for m in s.marks.order_by("subject_id")] for s in Student.objects.all()}
        call_command("seed_demo", "--reset", "--yes", stdout=StringIO())
        again = {s.roll_id: [m.marks for m in s.marks.order_by("subject_id")] for s in Student.objects.all()}
        self.assertEqual(first, again)   # the demo looks the same every time

        call_command("seed_demo", "--empty", "--yes", stdout=StringIO())
        self.assertFalse(Classroom.objects.exists() or Teacher.objects.exists() or User.objects.exists())

    def test_seed_refuses_to_mix(self):
        Classroom.add("Eight")
        with self.assertRaises(Exception):
            call_command("seed_demo", stdout=StringIO())
