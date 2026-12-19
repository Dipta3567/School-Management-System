"""Values every page (template) can use: the school's name and the menu."""

from .models import School

NAV = [
    ("school:dashboard", "Overview"),
    ("school:classes", "Classes"),
    ("school:students", "Students"),
    ("school:teachers", "Teachers"),
    ("school:subjects", "Subjects"),
    ("school:report", "Report"),
    ("school:settings", "Settings"),
]


def school_context(request):
    match = getattr(request, "resolver_match", None)
    current = f"school:{match.url_name}" if match else ""
    section = getattr(request, "nav_section", None)
    return {
        "school": School.current(),
        "nav": NAV,
        "nav_current": section or current,
    }
