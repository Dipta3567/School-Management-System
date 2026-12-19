"""
Views: one Python function per page. Each gets the browser's request and returns a
page (render) or sends the browser somewhere else (redirect).

The Python program had no menu: main.py made everything in code and ran
print(school). Each line of main.py is a form here:

    School("Abc", "Dhaka")             -> settings_page
    Classroom("Eight"), add_classroom  -> classes
    Student("Rahim", eight), admission -> students, class_detail (Students tab)
    Teacher("Abul Khan")               -> teachers
    Subject("Bangla", abul)            -> subjects
    eight.add_subjects(bangla)         -> class_detail (Subjects tab)
    eight.take_semester_final_exam()   -> class_exam, class_detail (Marks tab)
    print(school)                      -> report, report_txt, class_detail (Results tab)

The rules are NOT here; they're in models.py, so every page uses the same ones.
"""

from functools import wraps
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import services
from .forms import (AccountForm, AddSubjectToClassForm, AdmitForm, ClassroomForm, MarksSheetForm,
                    SchoolForm, SignInForm, StudentNameForm, SubjectForm, TeacherForm)
from .grading import MAX_MARKS, PASS_MARKS, calculate_grade
from .models import QUICK_EXAM_MARKS, Classroom, Mark, School, Student, Subject, Teacher
from .report import report_text, school_report

User = get_user_model()

DEMO = {"email": "office@example.com", "password": "demo1234"}


# ----- Helpers ----------------------------------------------------------------------------

def office_required(view):
    """Every page except the home page needs a signed-in office account."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, "Please sign in first.")
            return redirect("school:home")
        return view(request, *args, **kwargs)
    return wrapper


def section(name):
    """Marks which item of the top menu to light up (for pages that aren't in it)."""
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            request.nav_section = name
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def _url(name, *args, **params):
    """Address of a page with ?tab=... (and anything else) on the end."""
    params = {k: v for k, v in params.items() if v}
    return reverse(name, args=args) + ("?" + urlencode(params) if params else "")


def _show(request, outcome, url):
    """Show an Outcome as a message and go to the page (Post/Redirect/Get:
    pressing refresh afterwards won't do it twice)."""
    (messages.success if outcome.ok else messages.error)(request, outcome.message)
    return redirect(url)


def _confirm(request, **context):
    return render(request, "school/confirm.html", context)


def _edit(request, **context):
    return render(request, "school/edit.html", context)


# ----- Home: sign in, or make the first office account ---------------------------------

def home(request):
    if request.user.is_authenticated:
        return redirect("school:dashboard")
    first = services.no_accounts_yet()
    form = AccountForm() if first else SignInForm()
    if request.method == "POST":
        if first:
            form = AccountForm(request.POST)
            if form.is_valid():
                d = form.cleaned_data
                user = services.open_account(d["name"], d["email"], d["password1"])
                login(request, user)
                messages.success(request, f"Welcome, {user.first_name}. Your office account is ready.")
                return redirect("school:dashboard")
        else:
            form = SignInForm(request.POST)
            if form.is_valid():
                user, error = services.sign_in(form.cleaned_data["email"], form.cleaned_data["password"])
                if user:
                    login(request, user)
                    messages.success(request, f"Welcome, {user.first_name or user.email}.")
                    return redirect("school:dashboard")
                form.add_error(None, error)
    return render(request, "school/home.html", {
        "first": first, "form": form, "demo": DEMO,
        "demo_ready": User.objects.filter(username=DEMO["email"]).exists(),
    })


@require_POST
def sign_out(request):
    logout(request)
    messages.info(request, "You are signed out.")
    return redirect("school:home")


# ----- Overview -----------------------------------------------------------------------------

@office_required
def dashboard(request):
    rooms = []
    best = []
    for room in Classroom.objects.all():
        results = room.results()
        ready = [r for r in results if r.ready]
        rooms.append({
            "room": room, "students": len(results), "subjects": room.class_subjects.count(), "ready": len(ready),
            "passed": sum(1 for r in ready if r.grade != "F"),
            "top": min(ready, key=lambda r: r.position) if ready else None,
        })
        best += ready
    best.sort(key=lambda r: (-r.gpa, -r.total, r.student.classroom_id, r.student.roll_number))
    return render(request, "school/dashboard.html", {
        "rooms": rooms,
        "counts": {"classes": len(rooms), "students": Student.objects.count(),
                   "teachers": Teacher.objects.count(), "subjects": Subject.objects.count()},
        "best": best[:5],
    })


# ----- Classes ------------------------------------------------------------------------------

@office_required
def classes(request):
    form = ClassroomForm()
    if request.method == "POST":
        form = ClassroomForm(request.POST)
        if form.is_valid():
            outcome = Classroom.add(form.cleaned_data["name"])
            if outcome.ok:
                return _show(request, outcome, _url("school:class_detail", outcome.obj.pk))
            form.add_error("name", outcome.message)
    rooms = Classroom.objects.annotate(n_students=Count("students", distinct=True),
                                       n_subjects=Count("class_subjects", distinct=True))
    return render(request, "school/classes.html", {"form": form, "rooms": rooms})


CLASS_TABS = [("students", "Students"), ("subjects", "Subjects"), ("marks", "Marks"), ("results", "Results")]


@office_required
@section("school:classes")
def class_detail(request, pk):
    room = get_object_or_404(Classroom, pk=pk)
    tab = request.GET.get("tab", "students")
    if tab not in dict(CLASS_TABS):
        tab = "students"
    admit_form = StudentNameForm()
    subject_form = AddSubjectToClassForm(room)
    subjects = room.subject_list()

    # Marks tab: which subject's sheet is open
    sheet_subject = None
    if subjects:
        wanted = request.GET.get("subject") or request.POST.get("subject")
        sheet_subject = next((s for s in subjects if str(s.pk) == wanted), subjects[0])
    students = list(room.student_list().select_related("classroom"))
    existing = {}
    if sheet_subject:
        existing = dict(Mark.objects.filter(student__classroom=room, subject=sheet_subject)
                        .values_list("student_id", "marks"))
    sheet = MarksSheetForm(students, existing)

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "admit":
            tab = "students"
            admit_form = StudentNameForm(request.POST)
            if admit_form.is_valid():
                return _show(request, room.add_student(admit_form.cleaned_data["name"]),
                             _url("school:class_detail", room.pk))
        elif action == "add_subject":
            tab = "subjects"
            subject_form = AddSubjectToClassForm(room, request.POST)
            if subject_form.is_valid():
                return _show(request, room.add_subject(subject_form.cleaned_data["subject"]),
                             _url("school:class_detail", room.pk, tab="subjects"))
        elif action == "save_marks" and sheet_subject:
            tab = "marks"
            wanted = request.GET.get("subject") or request.POST.get("subject")
            if wanted and str(sheet_subject.pk) != wanted:
                # The sheet's subject was taken out of the class after the page was opened.
                # Don't save these marks under another subject (the first one, above).
                messages.error(request, f"Class {room.name} doesn't take that subject any more. "
                                        "Nothing was saved.")
                return redirect(_url("school:class_detail", room.pk, tab="marks"))
            sheet = MarksSheetForm(students, existing, request.POST)
            if sheet.is_valid():
                return _show(request, room.save_marks(sheet_subject, sheet.marks()),
                             _url("school:class_detail", room.pk, tab="marks", subject=sheet_subject.pk))
            messages.error(request, "Some marks need fixing. Nothing was saved yet.")

    results = room.results() if tab in ("results", "students") else None
    return render(request, "school/class_detail.html", {
        "room": room, "tabs": CLASS_TABS, "tab": tab, "subjects": subjects, "students": students,
        "admit_form": admit_form, "subject_form": subject_form, "sheet": sheet, "sheet_subject": sheet_subject,
        "results": results,
        "ready_count": sum(1 for r in results if r.ready) if results else 0,
        "saved_grades": {pk: calculate_grade(m) for pk, m in existing.items()},
        "marks_count": room.marks_count(), "max_marks": MAX_MARKS, "pass_marks": PASS_MARKS,
        "quick_low": QUICK_EXAM_MARKS[0], "quick_high": QUICK_EXAM_MARKS[1],
    })


@office_required
@section("school:classes")
def class_edit(request, pk):
    room = get_object_or_404(Classroom, pk=pk)
    back = _url("school:class_detail", room.pk)
    form = ClassroomForm(request.POST or None, initial={"name": room.name})
    if request.method == "POST" and form.is_valid():
        outcome = room.rename(form.cleaned_data["name"])
        if outcome.ok:
            return _show(request, outcome, back)
        form.add_error("name", outcome.message)
    return _edit(request, title=f"Rename class {room.name}", form=form, back=back, button="Save",
                 intro="Roll IDs use the class name, so they change with it (Eight--1 becomes the new name--1).")


@office_required
@section("school:classes")
def class_delete(request, pk):
    room = get_object_or_404(Classroom, pk=pk)
    if request.method == "POST":
        outcome = room.delete_if_empty()
        return _show(request, outcome, _url("school:classes") if outcome.ok else _url("school:class_detail", room.pk))
    n = room.students.count()
    return _confirm(request, title=f"Remove class {room.name}?", back=_url("school:class_detail", room.pk),
                    button="Remove the class", danger=True, blocked=bool(n),
                    intro=(f"Class {room.name} has {n} student{'s' if n != 1 else ''}. Remove them first."
                           if n else "The class and its subject list are removed. Subjects and teachers stay."))


@office_required
@section("school:classes")
def class_exam(request, pk):
    """Python: eight.take_semester_final_exam(), with random marks from each teacher."""
    room = get_object_or_404(Classroom, pk=pk)
    back = _url("school:class_detail", room.pk, tab="results")
    if request.method == "POST":
        return _show(request, room.take_semester_final_exam(), back)
    subjects, n_students, existing = room.subject_list(), room.students.count(), room.marks_count()
    blocked = not subjects or not n_students
    intro = (f"Each subject's teacher gives every student a random mark from {QUICK_EXAM_MARKS[0]} to "
             f"{QUICK_EXAM_MARKS[1]}, like the original console version. Good for a quick try; type real marks on the Marks tab.")
    if not subjects:
        intro = f"Class {room.name} has no subjects yet. Add subjects first."
    elif not n_students:
        intro = f"Class {room.name} has no students yet. Admit students first."
    rows = [("Class", room.name), ("Students", n_students),
            ("Subjects", ", ".join(f"{s.name} ({s.teacher.name})" for s in subjects) or "none")]
    if existing and not blocked:
        rows.append(("Marks replaced", f"{existing} mark{'s' if existing != 1 else ''} already entered will be replaced"))
    return _confirm(request, title=f"Run the quick exam for class {room.name}?", back=back,
                    button="Give random marks", danger=bool(existing), blocked=blocked, intro=intro, rows=rows)


@office_required
@section("school:classes")
def class_subject_remove(request, pk, subject_pk):
    room = get_object_or_404(Classroom, pk=pk)
    subject = get_object_or_404(Subject, pk=subject_pk)
    back = _url("school:class_detail", room.pk, tab="subjects")
    if request.method == "POST":
        return _show(request, room.remove_subject(subject), back)
    n = room.marks_count(subject)
    return _confirm(request, title=f"Take {subject.name} out of class {room.name}?", back=back,
                    button="Take it out", danger=True,
                    intro=(f"The {n} {subject.name} mark{'s' if n != 1 else ''} of this class will be deleted too."
                           if n else "No marks have been entered for it in this class yet.")
                    + " The subject stays in the school for other classes.")


# ----- Students ---------------------------------------------------------------------------

@office_required
def students(request):
    form = AdmitForm(initial={"classroom": request.GET.get("class")})
    if request.method == "POST":
        form = AdmitForm(request.POST)
        if form.is_valid():
            outcome = form.cleaned_data["classroom"].add_student(form.cleaned_data["name"])
            return _show(request, outcome, _url("school:students"))
    q = request.GET.get("q", "").strip()[:60]
    rows = Student.objects.select_related("classroom").order_by("classroom_id", "roll_number")
    if q:
        rows = rows.filter(Q(name__icontains=q) | Q(classroom__name__icontains=q))
    return render(request, "school/students.html", {
        "form": form, "q": q, "rows": rows[:500], "total": Student.objects.count(),
        "no_classes": not Classroom.objects.exists(),
    })


@office_required
@section("school:students")
def student_detail(request, pk):
    student = get_object_or_404(Student.objects.select_related("classroom"), pk=pk)
    form = StudentNameForm(initial={"name": student.name})
    if request.method == "POST":
        form = StudentNameForm(request.POST)
        if form.is_valid():
            return _show(request, student.rename(form.cleaned_data["name"]), _url("school:student_detail", pk))
    result = next(r for r in student.classroom.results() if r.student.pk == student.pk)
    return render(request, "school/student_detail.html", {"student": student, "result": result, "form": form,
                                                           "class_size": student.classroom.students.count()})


@office_required
@section("school:students")
def student_delete(request, pk):
    student = get_object_or_404(Student.objects.select_related("classroom"), pk=pk)
    if request.method == "POST":
        room = student.classroom
        return _show(request, student.remove(), _url("school:class_detail", room.pk))
    n = student.marks.count()
    return _confirm(request, title=f"Remove {student.name} ({student.roll_id})?", danger=True,
                    back=_url("school:student_detail", pk), button="Remove the student",
                    intro=(f"Their {n} mark{'s' if n != 1 else ''} will be deleted too. " if n else "")
                    + "The roll number is not given to anyone else.")


# ----- Teachers ---------------------------------------------------------------------------

@office_required
def teachers(request):
    form = TeacherForm()
    if request.method == "POST":
        form = TeacherForm(request.POST)
        if form.is_valid():
            outcome = Teacher.add(form.cleaned_data["name"])
            if outcome.ok:
                return _show(request, outcome, _url("school:teachers"))
            form.add_error("name", outcome.message)
    rows = Teacher.objects.prefetch_related("subjects__class_subjects__classroom")
    return render(request, "school/teachers.html", {"form": form, "rows": rows})


@office_required
@section("school:teachers")
def teacher_edit(request, pk):
    teacher = get_object_or_404(Teacher, pk=pk)
    back = _url("school:teachers")
    form = TeacherForm(request.POST or None, initial={"name": teacher.name})
    if request.method == "POST" and form.is_valid():
        outcome = teacher.rename(form.cleaned_data["name"])
        if outcome.ok:
            return _show(request, outcome, back)
        form.add_error("name", outcome.message)
    return _edit(request, title=f"Rename {teacher.name}", form=form, back=back, button="Save")


@office_required
@section("school:teachers")
def teacher_delete(request, pk):
    teacher = get_object_or_404(Teacher, pk=pk)
    back = _url("school:teachers")
    if request.method == "POST":
        return _show(request, teacher.delete_if_free(), back)
    names = list(teacher.subjects.values_list("name", flat=True))
    return _confirm(request, title=f"Remove {teacher.name}?", back=back, button="Remove the teacher",
                    danger=True, blocked=bool(names),
                    intro=(f"{teacher.name} teaches {', '.join(names)}. Give those subjects another teacher first."
                           if names else f"{teacher.name} teaches no subjects, so nothing else changes."))


# ----- Subjects ---------------------------------------------------------------------------

@office_required
def subjects(request):
    form = SubjectForm()
    if request.method == "POST":
        form = SubjectForm(request.POST)
        if form.is_valid():
            outcome = Subject.add(form.cleaned_data["name"], form.cleaned_data["teacher"])
            if outcome.ok:
                return _show(request, outcome, _url("school:subjects"))
            form.add_error("name", outcome.message)
    rows = Subject.objects.select_related("teacher").prefetch_related("class_subjects__classroom")
    return render(request, "school/subjects.html", {"form": form, "rows": rows,
                                                    "no_teachers": not Teacher.objects.exists()})


@office_required
@section("school:subjects")
def subject_edit(request, pk):
    subject = get_object_or_404(Subject, pk=pk)
    back = _url("school:subjects")
    form = SubjectForm(request.POST or None, initial={"name": subject.name, "teacher": subject.teacher_id})
    if request.method == "POST" and form.is_valid():
        outcome = subject.change(form.cleaned_data["name"], form.cleaned_data["teacher"])
        if outcome.ok:
            return _show(request, outcome, back)
        form.add_error("name", outcome.message)
    return _edit(request, title=f"Change {subject.name}", form=form, back=back, button="Save",
                 intro="A new teacher takes the subject in every class that has it.")


@office_required
@section("school:subjects")
def subject_delete(request, pk):
    subject = get_object_or_404(Subject, pk=pk)
    back = _url("school:subjects")
    if request.method == "POST":
        return _show(request, subject.delete_if_free(), back)
    rooms = list(Classroom.objects.filter(class_subjects__subject=subject).values_list("name", flat=True))
    return _confirm(request, title=f"Remove {subject.name}?", back=back, button="Remove the subject",
                    danger=True, blocked=bool(rooms),
                    intro=(f"Class {', '.join(rooms)} still {'takes' if len(rooms) == 1 else 'take'} {subject.name}. "
                           "Take it out of those classes first." if rooms
                           else f"No class takes {subject.name}, so no marks are lost."))


# ----- Report (Python: print(school)) --------------------------------------------------------

@office_required
def report(request):
    return render(request, "school/report.html", school_report())


@office_required
@section("school:report")
def report_txt(request):
    """The same report as text, in the layout the original console version printed."""
    response = HttpResponse(report_text(), content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="school-report.txt"'
    return response


# ----- Settings: the school and office accounts ------------------------------------------

@office_required
def settings_page(request):
    school = School.current()
    school_form = SchoolForm(initial={"name": school.name, "address": school.address})
    account_form = AccountForm()
    if request.method == "POST":
        if request.POST.get("action") == "school":
            school_form = SchoolForm(request.POST)
            if school_form.is_valid():
                school.name = school_form.cleaned_data["name"]
                school.address = school_form.cleaned_data["address"]
                school.save()
                messages.success(request, "Saved the school's name and address.")
                return redirect("school:settings")
        elif request.POST.get("action") == "account":
            account_form = AccountForm(request.POST)
            if account_form.is_valid():
                d = account_form.cleaned_data
                services.open_account(d["name"], d["email"], d["password1"])
                messages.success(request, f"Office account made for {d['name']} ({d['email']}). "
                                          "They can sign in now.")
                return redirect("school:settings")
    return render(request, "school/settings.html", {
        "school_form": school_form, "account_form": account_form,
        "accounts": User.objects.filter(is_active=True).order_by("date_joined"),
    })
