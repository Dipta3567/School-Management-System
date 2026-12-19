# School Management System

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white) ![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white) ![MySQL](https://img.shields.io/badge/MySQL-8-4479A1?logo=mysql&logoColor=white) ![SQLite](https://img.shields.io/badge/SQLite-supported-003B57?logo=sqlite&logoColor=white) ![Tests](https://img.shields.io/badge/tests-48%20passing-brightgreen) ![License](https://img.shields.io/badge/license-MIT-blue)

A Django web app that lets a school office manage classes, teachers, subjects, students, marks and results, with grades and GPA on the Bangladesh school grading scale.

Office staff sign in and run the school from the browser. They can create classes, teachers and subjects, assign subjects to classes, admit students (each gets a roll ID such as `Eight--3`), enter marks and see each student's grades, GPA, final result and position in class. A school report collects everything on one page and can be downloaded as plain text.

> **Practice project.** All schools, students and teachers in the demo data are made up. The app is set up for local use. Deploying it publicly needs more configuration (HTTPS, `DEBUG` off, a production web server and static file serving), which this repository does not cover.

## Screenshots

> This app is not hosted online. You can run it on your own computer in a few minutes with the [Quick start](#quick-start-sqlite) below; the demo data used in these screenshots comes with it.

| Overview: classes, top students and counts | A class page with its students and results |
| --- | --- |
| <img src="docs/screenshots/overview.png" alt="Overview: classes, top students and counts"> | <img src="docs/screenshots/class-detail.png" alt="A class page with its students and results"> |

| Students: search, open and admit students | A student's marks, grades, GPA and position in class |
| --- | --- |
| <img src="docs/screenshots/students.png" alt="Students: search, open and admit students"> | <img src="docs/screenshots/student-detail.png" alt="A student's marks, grades, GPA and position in class"> |

| The full school report (also downloadable as text) | Office sign-in page |
| --- | --- |
| <img src="docs/screenshots/report.png" alt="The full school report (also downloadable as text)"> | <img src="docs/screenshots/sign-in.png" alt="Office sign-in page"> |

## Quick start (SQLite)

The fastest way to try the app, without installing MySQL. For the full MySQL setup, see [Getting started](#getting-started).

```bash
git clone https://github.com/Dipta3567/School-Management-System.git
cd School-Management-System
python -m venv venv
venv\Scripts\activate            # macOS / Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env           # macOS / Linux: cp .env.example .env
```

Open `.env` and uncomment the line `DB_ENGINE=sqlite`. Then:

```bash
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open <http://127.0.0.1:8000>. Sign in with `office@example.com` / `demo1234`.

---

## Features

- **Classes:** add, rename and remove classes (a class that still has students cannot be removed). Each class page has **Students**, **Subjects**, **Marks** and **Results** tabs.
- **Students:** admit a student to a class with an automatically assigned roll number (`Eight--1`, `Eight--2`, ...). Roll numbers are never reused, even after a student leaves. Students can be searched by name or class, renamed and removed.
- **Teachers and subjects:** add, rename and remove teachers; add subjects with a teacher, change a subject's teacher, and remove subjects no class uses. One teacher can teach several subjects, and each subject has one teacher across the whole school.
- **Marks:** enter a whole class's marks for one subject on a single sheet (0–100; an empty box means "not marked yet"). A **quick exam** option fills in random marks from 50 to 100 for a fast demo, and asks for confirmation before replacing existing marks.
- **Results:** grade per subject (A+ 80+, A 70+, A- 60+, B 50+, C 40+, D 33+, F below 33), GPA out of 5.00, final grade and class position (ties share a position). An F in any subject makes the final result F. A student with missing marks shows "no result yet" with the missing subjects listed, rather than a made-up grade.
- **Overview and report:** the overview shows counts, per-class progress and the top students in the school. The report page shows the whole school and can be downloaded as `school-report.txt`. It also has print styles.
- **Office accounts:** on first launch, the home page creates the first office account. Further accounts are added from **Settings**, where the school's name and address are also set.
- **Security:** CSRF protection on every form, HTML auto-escaping, salted PBKDF2 password hashing, Django's password validators, a 30-second lockout after 3 failed sign-ins for an email, and database transactions with row locking so concurrent admissions cannot receive the same roll number.
- **Demo data:** a `seed_demo` management command fills the school with sample data. Django's admin site is available for inspecting the tables.

## Tech stack

| Part | Choice |
| --- | --- |
| Language | Python 3.10+ |
| Web framework | Django 5.2 |
| Database | MySQL 8 (default) or SQLite (for a quick local try) |
| MySQL driver | PyMySQL (pure Python, no compiler needed) |
| Configuration | python-dotenv and a `.env` file |
| Front end | Django templates and plain CSS, no JavaScript |

## Getting started

### Prerequisites

- **Python 3.10 or newer** (required by Django 5.2).
- **MySQL 8.0 or newer**, or MariaDB 10.5 or newer. This is optional: set `DB_ENGINE=sqlite` to use SQLite instead (see [Configuration](#configuration)).

### 1. Clone the repository

```bash
git clone https://github.com/Dipta3567/School-Management-System.git
cd School-Management-System
```

### 2. Create a virtual environment and install dependencies

**Windows (PowerShell):**

```powershell
py -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks the activation script, use Command Prompt and run `venv\Scripts\activate.bat` instead.

**macOS / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Create the `.env` file

**Windows:**

```powershell
copy .env.example .env
```

**macOS / Linux:**

```bash
cp .env.example .env
```

Edit `.env` and set at least `DJANGO_SECRET_KEY`. Generate a value with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

To try the app without MySQL, uncomment `DB_ENGINE=sqlite` in `.env` and skip step 4.

### 4. Create the MySQL database (MySQL only)

Sign in to MySQL as an administrator (for example with `mysql -u root -p` or MySQL Workbench) and run the following, replacing `choose-a-password`:

```sql
CREATE DATABASE school_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'school_user'@'localhost' IDENTIFIED BY 'choose-a-password';
GRANT ALL PRIVILEGES ON school_db.* TO 'school_user'@'localhost';
GRANT ALL PRIVILEGES ON test_school_db.* TO 'school_user'@'localhost';
```

The last grant lets Django create the temporary `test_school_db` database when the tests run. Put the same password in `DB_PASSWORD` in `.env`.

### 5. Create the tables

```bash
python manage.py migrate
```

### 6. Load demo data (optional)

```bash
python manage.py seed_demo
```

This creates three classes, five teachers, six subjects and eleven students with marks, plus a demo office account:

- **Email:** `office@example.com`
- **Password:** `demo1234`

These demo credentials are shown on the sign-in page while the demo account exists, so do not use the demo data on a server others can reach.

Other options (both ask for confirmation; add `--yes` to skip it):

- `python manage.py seed_demo --reset`: delete all school data and office accounts (superusers are kept), then reload the demo.
- `python manage.py seed_demo --empty`: delete all school data and office accounts, and leave the school empty.

Skip this step to start with an empty school. The home page then asks for the first office account.

## Running the app

```bash
python manage.py runserver
```

Open http://127.0.0.1:8000 and sign in (or create the first office account). Press `Ctrl+C` to stop the server.

### Usage overview

1. **Overview:** counts of classes, students, teachers and subjects; each class's progress; the top students.
2. **Classes:** add a class, then open it:
   - **Students** tab: admit students.
   - **Subjects** tab: add or remove subjects for the class.
   - **Marks** tab: pick a subject, enter every student's mark and save, or run the quick exam.
   - **Results** tab: grades, GPA, final grade and position for each student.
3. **Students:** search, open a student's marks sheet and result, rename or remove.
4. **Teachers** and **Subjects:** add, rename or change, and remove.
5. **Report:** the whole school on one page, with **Download as text**.
6. **Settings:** the school's name and address, and office accounts.

### Django admin (optional)

```bash
python manage.py createsuperuser
```

Then open http://127.0.0.1:8000/django-admin/ to browse the tables. The school itself is managed from the normal pages.

## Configuration

All settings are read from `.env` (next to `manage.py`) or from environment variables of the same name. Real environment variables take precedence over `.env`.

| Variable | Default | Description |
| --- | --- | --- |
| `DJANGO_DEBUG` | `0` | `1` enables debug pages and lets `runserver` serve the CSS. `.env.example` sets it to `1` for local use. |
| `DJANGO_SECRET_KEY` | none | Required when `DJANGO_DEBUG` is off. With debug on, an insecure development key is used if it is empty. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated host names the app will serve. |
| `DB_ENGINE` | `mysql` | Set to `sqlite` to use a local `db.sqlite3` file instead of MySQL. |
| `DB_NAME` | `school_db` | MySQL database name. |
| `DB_USER` | `school_user` | MySQL user. |
| `DB_PASSWORD` | empty | MySQL password. |
| `DB_HOST` | `127.0.0.1` | MySQL host. |
| `DB_PORT` | `3306` | MySQL port. |
| `DJANGO_TIME_ZONE` | `Asia/Dhaka` | Time zone for the app. |
| `SCHOOL_NAME` | `Abc` | School name used the first time the app starts. It can be changed later in Settings. |
| `SCHOOL_ADDRESS` | `Dhaka` | School address used the first time the app starts. It can be changed later in Settings. |

`.env` holds secrets and is listed in `.gitignore`. Never commit it.

## Running the tests

```bash
python manage.py test
```

Django creates a temporary test database, runs the suite and deletes it afterwards, so existing data is not touched. The suite has 48 tests covering:

- **Regression against the original program:** `school/test_data/original-python-outputs.json` records the state and printed output of the original console version of this project across 19 scenarios. The tests replay each step in the web app and compare the results. Steps where the original behaved incorrectly are listed explicitly in `FIXED` in `school/tests.py`, along with the expected difference.
- **Business rules:** unique names, roll numbers that are never reused, removing items still in use, the 0–100 mark range, the F rule, missing marks, ties in positions, re-running the exam, and saving marks sheets.
- **Pages:** sign-in and first-account creation, every page and tab, admissions, marks sheets with invalid input, the quick exam, report download, redirects for signed-out visitors, the sign-in lockout, CSRF enforcement and HTML escaping.
- **`seed_demo`**, including `--reset` and `--empty`.

The full suite has been run and passes on SQLite (Windows 11, Python 3.14, Django 5.2). The project is also configured for MySQL 8. Running the suite against MySQL needs the `test_school_db` grant from step 4.

## Project structure

```
school-management/
├── manage.py                  Django command-line entry point
├── requirements.txt           Python dependencies
├── .env.example               Example configuration (copy to .env)
├── config/
│   ├── settings.py            Settings, read from .env
│   ├── urls.py                Root URL configuration
│   └── asgi.py, wsgi.py       Server entry points
└── school/                    The application
    ├── models.py              Tables and business rules (classes, students, subjects, marks, results)
    ├── grading.py             Grading scale, grade points, GPA
    ├── views.py               One function per page
    ├── forms.py               Form validation, including the marks sheet
    ├── urls.py                Page URLs
    ├── services.py            Office accounts and sign-in lockout
    ├── report.py              Whole-school report (HTML data and text download)
    ├── context_processors.py  School name and navigation for every page
    ├── admin.py               Django admin registrations
    ├── templatetags/          Template filters (grade colours, ordinals)
    ├── templates/school/      HTML templates
    ├── static/school/         Stylesheet
    ├── management/commands/   seed_demo command
    ├── migrations/            Database migrations
    ├── tests.py               Test suite
    └── test_data/             Recorded output of the original console program
```

## Design notes

- **One teacher per subject** across the whole school. Changing a subject's teacher applies to every class that takes it.
- **Roll IDs** have the form `ClassName--number`. Each class keeps a counter, so a number is never reissued. Renaming a class changes its students' roll IDs.
- **Results are calculated on demand** from the stored marks rather than saved, so they never go out of date. GPAs use exact fractions and are displayed to two decimals (rounded half up).
- **Missing marks:** a result is produced only when a student has a mark in every subject of their class. Removing a subject from a class also deletes that class's marks for it (the confirmation page shows how many).
- **Accounts:** only office staff sign in. Every office account has full access. Sessions end when the browser closes or after 30 minutes of inactivity.
- **Sign-in lockout** state is held in Django's in-memory cache, so restarting the server clears it.

## Troubleshooting

| Problem | Likely cause |
| --- | --- |
| `Access denied for user 'school_user'` | `DB_PASSWORD` in `.env` does not match the MySQL user, or the user was not created (step 4). |
| `Can't connect to MySQL server on '127.0.0.1'` | MySQL is not running. Start the MySQL service. |
| `Unknown database 'school_db'` | Run the `CREATE DATABASE` statement from step 4. |
| `Set DJANGO_SECRET_KEY in your .env file` | `.env` is missing, or `DJANGO_SECRET_KEY` is empty while `DJANGO_DEBUG` is off. |
| `'cryptography' package is required` | Reinstall dependencies inside the virtual environment: `pip install -r requirements.txt`. |
| `No module named 'django'` | The virtual environment is not active. |
| Pages have no styling | `runserver` only serves static files when `DJANGO_DEBUG=1`. |
| MariaDB version error | Django 5.2 requires MariaDB 10.5 or newer. Some older XAMPP bundles ship 10.4. |

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
