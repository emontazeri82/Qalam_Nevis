from forms.auth import BilingualForm
from wtforms import (
  StringField,
  SelectField,
  TextAreaField,
  HiddenField,
)
from wtforms.validators import (
  DataRequired,
  Length,
  Optional,
  AnyOf,
  ValidationError,
)

from utils.sanitization import has_meaningful_content

class ArticleForm(BilingualForm):
    title = StringField("title", 
        validators=[DataRequired(), Length(max=180)]
    )
    category = SelectField("category",
        validators = [DataRequired()]
     )
    article_language = SelectField("Article Language",
          choices=[
              ("en", "English"),
              ("fa", "فارسی")
          ],
          validators = [DataRequired()]
    )
    excerpt = TextAreaField("Excerpt",
          validators = [Optional(), Length(max=500)]
    )
    body = HiddenField("Article body")

    action = HiddenField(
        "Action",
        validators=[
            DataRequired(),
            AnyOf(["draft", "submit"]),
        ],
    )
    def validate_body(self, field: HiddenField) -> None:
        if self.action.data != "submit":
            return
        
        body: str = field.data or ""
        if not has_meaningful_content(body):
            message: str = self.translations["body"][self.lang]["submit_required"]
            raise ValidationError(message)
    translations = {
        "title": {
            "en": {
                "label": "Article title",
                "messages": [
                    "Please enter an article title.",
                    "The title cannot exceed 180 characters.",
                ],
            },
            "fa": {
                "label": "عنوان مقاله",
                "messages": [
                    "لطفاً عنوان مقاله را وارد کنید.",
                    "عنوان مقاله نباید بیشتر از ۱۸۰ کاراکتر باشد.",
                ],
            },
        },

        "category": {
            "en": {
                "label": "Category",
                "messages": [
                    "Please select a category.",
                ],
            },
            "fa": {
                "label": "دسته‌بندی",
                "messages": [
                    "لطفاً یک دسته‌بندی انتخاب کنید.",
                ],
            },
        },

        "article_language": {
            "en": {
                "label": "Article language",
                "messages": [
                    "Please select an article language.",
                ],
            },
            "fa": {
                "label": "زبان مقاله",
                "messages": [
                    "لطفاً زبان مقاله را انتخاب کنید.",
                ],
            },
        },

        "excerpt": {
            "en": {
                "label": "Excerpt",
                "messages": [
                    None,
                    "The excerpt cannot exceed 500 characters.",
                ],
            },
            "fa": {
                "label": "خلاصه مقاله",
                "messages": [
                    None,
                    "خلاصه مقاله نباید بیشتر از ۵۰۰ کاراکتر باشد.",
                ],
            },
        },

        "body": {
            "en": {
                "label": "Article body",
                "messages": [None],
                "submit_required": (
                    "Please write your article before "
                    "submitting it for review."
                ),
            },
            "fa": {
                "label": "متن مقاله",
                "messages": [None],
                "submit_required": (
                    "لطفاً پیش از ارسال مقاله برای بررسی، "
                    "متن مقاله را وارد کنید."
                ),
            },
        },
        "action": {
            "en": {
                "label": "Article action",
                "messages": [
                    "Please select an article action.",
                    "Invalid article action.",
                ],
            },
            "fa": {
                "label": "عملیات مقاله",
                "messages": [
                    "لطفاً عملیات مقاله را انتخاب کنید.",
                    "عملیات انتخاب‌شده معتبر نیست.",
                ],
            },
        },
    }
