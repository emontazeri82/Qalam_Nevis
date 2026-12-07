from forms.base import BilingualForm

from wtforms import HiddenField
from wtforms.validators import DataRequired, AnyOf


ALLOWED_WRITER_ACTIONS: tuple[str, ...] = (
    "deactivate",
    "reactivate",
    "assign_editor",
    "remove_editor",
)


class WriterManagementForm(BilingualForm):

    action = HiddenField(
        validators=[
            DataRequired(),
            AnyOf(ALLOWED_WRITER_ACTIONS),
        ],
    )

    translations = {
        "action": {
            "en": {
                "label": "Writer Action",
                "messages": [
                    "Writer action is required.",
                    "Invalid writer management action.",
                ],
            },
            "fa": {
                "label": "عملیات مدیریت نویسنده",
                "messages": [
                    "انتخاب عملیات الزامی است.",
                    "عملیات مدیریت نویسنده نامعتبر است.",
                ],
            },
        },
    }