from copy import copy
from typing import Any

from flask_wtf import FlaskForm


class BilingualForm(FlaskForm):

    translations: dict[
        str, dict[str, dict[str, Any]]
    ] = {}

    def __init__(
        self,
        *args: Any,
        lang: str = "en",
        **kwargs: Any,
    ) -> None:

        if lang not in ("en", "fa"):
            raise ValueError("Unsupported language")

        self.lang: str = lang

        super().__init__(*args, **kwargs)

        for field_name, languages in self.translations.items():

            field = getattr(self, field_name)

            translation = languages[self.lang]

            field.label.text = translation["label"]

            # Copy validators to avoid modifying shared objects.
            field.validators = [
                copy(validator)
                for validator in field.validators
            ]

            for validator, message in zip(
                field.validators,
                translation["messages"],
            ):
                if message is not None:
                    validator.message = message