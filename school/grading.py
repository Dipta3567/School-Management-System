"""
The grading rules. Python: the three @staticmethods in school.py
(calculate_grade, grade_to_value, value_to_grade) and Student.calculate_final_grade
in person.py.

These are plain functions with no database, so they are easy to test and to read.
The grade scale is the Bangladesh school scale from the original program.
"""

import math
from fractions import Fraction

MAX_MARKS = 100   # Python: Subject.max_marks (it was there but never used)
PASS_MARKS = 33   # Python: Subject.pass_marks (also never used)

# Grade letter -> grade point. Python: the grade_map dict in grade_to_value.
GRADE_POINTS = {
    "A+": Fraction(5),
    "A": Fraction(4),
    "A-": Fraction(7, 2),   # 3.50
    "B": Fraction(3),
    "C": Fraction(2),
    "D": Fraction(1),
    "F": Fraction(0),
}
GRADES = list(GRADE_POINTS)   # best first

# (lowest mark, grade). Same bands as calculate_grade.
MARK_BANDS = [(80, "A+"), (70, "A"), (60, "A-"), (50, "B"), (40, "C"), (PASS_MARKS, "D"), (0, "F")]


def check_marks(marks):
    """Marks must be a number from 0 to 100. Python graded 105 and -5 as 'F'."""
    if isinstance(marks, bool) or not isinstance(marks, (int, float, Fraction)):
        raise ValueError("Marks must be a number.")
    if not 0 <= marks <= MAX_MARKS:
        raise ValueError(f"Marks must be from 0 to {MAX_MARKS}.")
    return marks


def calculate_grade(marks):
    """Python: School.calculate_grade(marks).  80-100 A+, 70-79 A, 60-69 A-,
    50-59 B, 40-49 C, 33-39 D, below 33 F."""
    check_marks(marks)
    for lowest, grade in MARK_BANDS:
        if marks >= lowest:
            return grade
    return "F"   # never reached: every mark from 0 up is in a band


def grade_to_value(grade):
    """Python: School.grade_to_value(grade)."""
    return GRADE_POINTS[grade]


def value_to_grade(value):
    """Python: School.value_to_grade(value). A GPA from 0.00 to 5.00 back to a letter.
    Python returned the text 'Invalid Value!!' as if it were a grade; now it's an error."""
    if not 0 <= value <= 5:
        raise ValueError("A GPA must be from 0.00 to 5.00.")
    if value == 5:
        return "A+"
    for lowest, grade in ((4, "A"), (Fraction(7, 2), "A-"), (3, "B"), (2, "C"), (1, "D")):
        if value >= lowest:
            return grade
    return "F"


def final_grade(subject_grades):
    """Python: Student.calculate_final_grade(). Takes the grade of every subject and
    returns (gpa, letter), or (None, None) when there are no grades at all.

    Two changes from the Python:
    - No grades means no result yet (Python said "F with GPA = 0.0").
    - An F in any subject means the final grade is F with GPA 0.00, as on the
      Bangladesh board results (Python took the average, so A+ and F gave a C).
    The GPA is an exact fraction (no 4.333333333333333 rounding errors); show it
    with format_gpa().
    """
    grades = list(subject_grades)
    if not grades:
        return None, None
    if "F" in grades:
        return Fraction(0), "F"
    gpa = sum(grade_to_value(g) for g in grades) / len(grades)
    return gpa, value_to_grade(gpa)


def format_gpa(gpa):
    """4.333... -> '4.33', 3.666... -> '3.67' (rounded half up, the usual way).
    Python printed the whole float: 'GPA = 4.333333333333333'."""
    if gpa is None:
        return ""
    hundredths = math.floor(Fraction(gpa) * 100 + Fraction(1, 2))
    return f"{hundredths // 100}.{hundredths % 100:02d}"
