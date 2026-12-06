"""Password rules added in auth plan A1 (the others are Django's own, see AUTH_PASSWORD_VALIDATORS)."""

from django.core.exceptions import ValidationError


class MaximumLengthValidator:
    """Long passphrases are welcome, but not megabytes of text sent to a slow hash function."""

    def __init__(self, max_length=128):
        self.max_length = max_length

    def validate(self, password, user=None):
        if len(password) > self.max_length:
            raise ValidationError(f"Use at most {self.max_length} characters.", code="password_too_long")

    def get_help_text(self):
        return f"Your password can be up to {self.max_length} characters long."


class BreachedPasswordValidator:
    """Auth plan A6 (ASVS 2.1.7): refuse passwords known from data breaches (see breached.py for the sources)."""

    def validate(self, password, user=None):
        from .breached import times_breached

        n = times_breached(password)
        if n:
            raise ValidationError(
                "This password has appeared in data breaches"
                + (f" ({n:,} times)" if n > 1 else "") + ", so attackers try it first. Please choose another one.",
                code="password_breached")

    def get_help_text(self):
        return "Your password must not be one that has appeared in a data breach."
