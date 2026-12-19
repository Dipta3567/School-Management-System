"""
Office accounts and signing in. The Python program had no accounts at all
(anyone who ran main.py could change everything); here the school office signs in.

Used by the views and by the seed_demo command.
"""

import time

from django.contrib.auth import authenticate, get_user_model
from django.core.cache import cache

User = get_user_model()

MAX_TRIES = 3       # wrong passwords before the form waits
LOCK_SECONDS = 30


def no_accounts_yet():
    """True on the very first run: the home page then asks for the first office account."""
    return not User.objects.exists()


def open_account(name, email, password):
    """A new office account. The username is the email in lower case, so an email can
    be used once. set_password() keeps only a salted hash, never the password."""
    email = email.strip().lower()
    user = User(username=email, email=email, first_name=name[:150], is_staff=False)
    user.set_password(password)
    user.save()
    return user


def _key(email):
    return f"school-signin:{email}"


def sign_in(email, password):
    """Returns (user, error)."""
    email = (email or "").strip().lower()
    key = _key(email)
    state = cache.get(key) or {"tries": 0, "locked_until": 0}
    now = time.time()
    if state["locked_until"] > now:
        wait = int(state["locked_until"] - now + 0.999)
        return None, f"Too many wrong tries. Please wait {wait} seconds and try again."
    if state["locked_until"]:
        state = {"tries": 0, "locked_until": 0}

    user = authenticate(username=email, password=password) if email and password else None
    if user is not None:
        cache.delete(key)
        return user, None

    state["tries"] += 1
    if state["tries"] >= MAX_TRIES:
        state["locked_until"] = now + LOCK_SECONDS
        cache.set(key, state, LOCK_SECONDS + 5)
        return None, f"Too many wrong tries. Please wait {LOCK_SECONDS} seconds and try again."
    cache.set(key, state, 15 * 60)
    left = MAX_TRIES - state["tries"]
    return None, f"Wrong email or password. {left} {'try' if left == 1 else 'tries'} left before a short wait."
