"""
The whole-school report. Python: School.__repr__(), which main.py ran with print(school).

school_report() gathers everything once for the Report page. report_text() writes it
in the same layout the Python printed, for the "Download as text" button.

Python's __repr__ printed the report itself and returned '' (so print(school) added
one more empty line), and it worked out every grade again each time it was called.
Here building the report only reads; nothing is printed or changed.
"""

from .models import Classroom, School, Subject


def school_report():
    school = School.current()
    classes = []
    for room in Classroom.objects.all():
        classes.append({
            "room": room,
            "students": list(room.student_list()),
            "subjects": room.subject_list(),
            "results": room.results(),
        })
    return {
        "school": school,
        "classes": classes,
        # Python: school.teachers = {"Bangla": abul, ...}, in the order subjects were added
        "subject_teachers": list(Subject.objects.select_related("teacher")),
    }


def report_text(data=None):
    data = data or school_report()
    school = data["school"]
    out = [f"School : {school.name}{', ' + school.address if school.address else ''}\n"]
    w = out.append

    w("\nAll Classroom\n\n")
    for c in data["classes"]:
        w(f"{c['room'].name}\n")

    w("\nAll Students\n\n")
    for c in data["classes"]:
        w(f"\n\n----{c['room'].name.upper()} ClassRoom Students\n\n")
        for s in c["students"]:
            w(f"{s.name}\n")
    w("\n")

    for c in data["classes"]:
        w(f"\n\n----{c['room'].name.upper()} ClassRoom Subjects and Teachers\n\n")
        for sub in c["subjects"]:
            w(f"{sub.name} - {sub.teacher.name}\n")
    w("\n")

    w("\n\n-------All Teachers\n\n\n")
    for sub in data["subject_teachers"]:
        w(f"{sub.name} - {sub.teacher.name}\n")
    w("\n")

    w("\n\nStudents Result\n\n\n")
    for c in data["classes"]:
        w(f"\n\n----{c['room'].name.upper()} Classroom Student Result\n\n\n")
        for r in c["results"]:
            for subject, marks, grade in r.lines:
                if marks is not None:
                    w(f"{r.student.name} {subject.name} {marks} {grade}\n")
            w(r.summary() + "\n\n")
    w("\n")
    return "".join(out)
