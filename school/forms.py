"""
Forms read what was typed and check it. They replace input() in a console program:
a wrong value shows a message next to the box instead of crashing.
"""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

from .grading import MAX_MARKS
from .models import NAME_MAX, Classroom, Subject, Teacher, clean_name

User = get_user_model()


class NameField(forms.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault("max_length", NAME_MAX)
        super().__init__(**kwargs)
        self.widget.attrs.setdefault("autocomplete", "off")

    def clean(self, value):
        value = super().clean(clean_name(value))
        if value and not any(ch.isalnum() for ch in value):
            raise forms.ValidationError("Please use letters or numbers.")
        return value


# ----- Signing in and office accounts ---------------------------------------------------

class SignInForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"autocomplete": "username"}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
                               strip=False)


class AccountForm(forms.Form):
    """A new office account (the first one on the home page, others on Settings)."""
    name = NameField(label="Your name")
    email = forms.EmailField()
    password1 = forms.CharField(label="Password", strip=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                                help_text="At least 8 characters, not only numbers, not a common password.")
    password2 = forms.CharField(label="Password again", strip=False,
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(username=email).exists():
            raise forms.ValidationError("There is already an account with this email.")
        return email

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords are different.")
        elif p1:
            user = User(username=data.get("email", ""), email=data.get("email", ""), first_name=data.get("name", ""))
            try:
                validate_password(p1, user)
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return data


class SchoolForm(forms.Form):
    """Python: School("Abc", "Dhaka")."""
    name = forms.CharField(label="School name", max_length=100)
    address = forms.CharField(max_length=200, required=False)

    def clean_name(self):
        return clean_name(self.cleaned_data["name"])

    def clean_address(self):
        return clean_name(self.cleaned_data["address"])


# ----- Classes, teachers, subjects, students ---------------------------------------------

class ClassroomForm(forms.Form):
    name = NameField(label="Class name", help_text="For example Eight, Nine or Ten.")


class TeacherForm(forms.Form):
    name = NameField(label="Teacher's name")


class TeacherChoice(forms.ModelChoiceField):
    def __init__(self, **kwargs):
        super().__init__(queryset=Teacher.objects.all(), empty_label="Choose a teacher", **kwargs)


class SubjectForm(forms.Form):
    """Python: Subject("Bangla", abul)."""
    name = NameField(label="Subject name")
    teacher = TeacherChoice()


class StudentNameForm(forms.Form):
    name = NameField(label="Student's name")


class AdmitForm(forms.Form):
    """Python: Student("Rahim", eight) then school.student_admission(rahim)."""
    name = NameField(label="Student's name")
    classroom = forms.ModelChoiceField(label="Class", queryset=Classroom.objects.all(), empty_label="Choose a class")


class AddSubjectToClassForm(forms.Form):
    """Python: eight.add_subjects(bangla)."""
    subject = forms.ModelChoiceField(queryset=Subject.objects.none(), empty_label="Choose a subject")

    def __init__(self, classroom, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["subject"].queryset = (Subject.objects.select_related("teacher")
                                           .exclude(class_subjects__classroom=classroom))
        self.fields["subject"].label_from_instance = lambda s: f"{s.name} ({s.teacher.name})"


class MarksSheetForm(forms.Form):
    """New: one box per student for one subject. An empty box means no mark."""

    def __init__(self, students, existing, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.students = list(students)
        for s in self.students:
            self.fields[f"m{s.pk}"] = forms.IntegerField(
                label=f"{s.roll_id} {s.name}", required=False, min_value=0, max_value=MAX_MARKS,
                initial=existing.get(s.pk),
                widget=forms.NumberInput(attrs={"min": 0, "max": MAX_MARKS, "inputmode": "numeric"}),
                error_messages={"min_value": f"From 0 to {MAX_MARKS}.", "max_value": f"From 0 to {MAX_MARKS}.",
                                "invalid": "A whole number, please."})

    def rows(self):
        return [(s, self[f"m{s.pk}"]) for s in self.students]

    def marks(self):
        """Only the students whose box was on the sent sheet. A student admitted after the
        page was opened had no box, and must keep their mark (not have it cleared)."""
        return {s.pk: self.cleaned_data.get(f"m{s.pk}") for s in self.students if f"m{s.pk}" in self.data}
