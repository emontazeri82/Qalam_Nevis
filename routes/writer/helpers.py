from sqlalchemy import select
from models.extensions import db
from models import Category
from forms.article import ArticleForm


def populate_category_choices(form: ArticleForm, lang: str):
    categories = db.session.scalars(
        select(Category)
        .where(Category.is_active.is_(True))
        .order_by(Category.sort_order, Category.slug)
    ).all()

    form.category.choices = [
        (
            str(category.id),
            category.name_fa if lang == "fa" else category.name_en
        )
        for category in categories
    ]

    return categories