from forms.base import BilingualForm

from wtforms import (
    StringField,
    PasswordField,
    BooleanField,
    SubmitField,
    EmailField,
)
from wtforms.validators import (
    DataRequired,
    Length,
    Email,
    EqualTo,
)



class LoginForm(BilingualForm):
    username = StringField(
        "Username",
        filters=[lambda value: value.strip() if value is not None else ""],
        validators=[
            DataRequired(),
            Length(min=3, max=30),
        ],
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(max=128)
        ],
    )

    remember = BooleanField("Remember me")
    submit = SubmitField("Sign in")

    translations = {
        "username": {
            "en": {
                "label": "Username",
                "messages": [
                    "Username is required.",
                    "Username must be between 3 and 30 characters.",
                ],
            },
            "fa": {
                "label": "نام کاربری",
                "messages": [
                    "نام کاربری الزامی است.",
                    "نام کاربری باید بین ۳ تا ۳۰ کاراکتر باشد.",
                ],
            },
        },
        "password": {
            "en": {
                "label": "Password",
                "messages": [
                    "Password is required.",
                    "Password must not exceed 128 characters.",
                ],
            },
            "fa": {
                "label": "رمز عبور",
                "messages": [
                    "رمز عبور الزامی است.",
                    "رمز عبور نباید بیشتر از ۱۲۸ کاراکتر باشد.",
                ],
            },
        },
        "remember": {
            "en": {"label": "Remember me", "messages": []},
            "fa": {"label": "مرا به خاطر بسپار", "messages": []},
        },
        "submit": {
            "en": {"label": "Sign in", "messages": []},
            "fa": {"label": "ورود", "messages": []},
        },
    }


class RegisterForm(BilingualForm):
    name = StringField(
        "Display name or pen name",
        filters=[
            lambda value: value.strip() if value is not None else ""
        ],
        validators=[
            DataRequired(),
            Length(min=2, max=160),
        ],
    )

    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=30),
        ],
    )

    email = EmailField(
        "Email",
        validators=[
            DataRequired(),
            Email(),
        ],
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8, max=128),
        ],
    )

    confirm_password = PasswordField(
        "Confirm password",
        validators=[
            DataRequired(),
            EqualTo("password"),
        ],
    )

    submit = SubmitField("Create account")

    translations = {
        "name": {
            "en": {
                "label": "Display name or pen name",
                "messages": [
                    "Display name is required.",
                    "Display name must be between 2 and 160 characters.",
                ],
            },
            "fa": {
                "label": "نام نمایشی یا نام مستعار",
                "messages": [
                    "وارد کردن نام نمایشی الزامی است.",
                    "نام نمایشی باید بین ۲ تا ۱۶۰ کاراکتر باشد.",
                ],
            },
        },
        "username": {
            "en": {
                "label": "Username",
                "messages": [
                    "Username is required.",
                    "Username must be between 3 and 30 characters.",
                ],
            },
            "fa": {
                "label": "نام کاربری",
                "messages": [
                    "نام کاربری الزامی است.",
                    "نام کاربری باید بین ۳ تا ۳۰ کاراکتر باشد.",
                ],
            },
        },
        "email": {
            "en": {
                "label": "Email address",
                "messages": [
                    "Email is required.",
                    "Please enter a valid email address.",
                ],
            },
            "fa": {
                "label": "آدرس ایمیل",
                "messages": [
                    "آدرس ایمیل الزامی است.",
                    "آدرس ایمیل معتبر نیست.",
                ],
            },
        },
        "password": {
            "en": {
                "label": "Password",
                "messages": [
                    "Password is required.",
                    "Password must be between 8 and 128 characters.",
                ],
            },
            "fa": {
                "label": "رمز عبور",
                "messages": [
                    "رمز عبور الزامی است.",
                    "رمز عبور باید بین ۸ تا ۱۲۸ کاراکتر باشد.",
                ],
            },
        },
        "confirm_password": {
            "en": {
                "label": "Confirm password",
                "messages": [
                    "Please confirm your password.",
                    "Passwords do not match.",
                ],
            },
            "fa": {
                "label": "تکرار رمز عبور",
                "messages": [
                    "تکرار رمز عبور الزامی است.",
                    "رمزهای عبور مطابقت ندارند.",
                ],
            },
        },
        "submit": {
            "en": {"label": "Create account", "messages": []},
            "fa": {"label": "ایجاد حساب", "messages": []},
        },
    }
