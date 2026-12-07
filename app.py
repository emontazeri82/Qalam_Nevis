
import os
from uuid import UUID

from dotenv import load_dotenv

load_dotenv(".env")

from flask import Flask, abort, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from models import User

from models.extensions import db, migrate, login_manager, csrf, cache, limiter


from routes.auth import auth_bp

from routes.writer import writer_bp
from routes.writer.dashboard import dashboard_bp
from routes.writer import media
from routes.writer import articles

from routes.admin import admin_bp
from routes.public import public_bp

from services.media_service import media_url


app: Flask = Flask(__name__)


# Application configuration

# Cache configuration

app.config["CACHE_TYPE"] = "RedisCache"
app.config["CACHE_REDIS_URL"] = os.environ["CACHE_REDIS_URL"]
app.config["CACHE_DEFAULT_TIMEOUT"] = 60

# Rate limiting configuration

app.config["RATELIMIT_STORAGE_URI"] = os.environ["RATELIMIT_STORAGE_URI"]

app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024
app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["DATABASE_URL"]


# Template globals

app.add_template_global(media_url, name="media_url")


# Initialize extensions

db.init_app(app)
migrate.init_app(app, db)
login_manager.init_app(app)
csrf.init_app(app)
cache.init_app(app)
limiter.init_app(app)

# Register blueprints

app.register_blueprint(auth_bp)
app.register_blueprint(writer_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(admin_bp)
app.register_blueprint(public_bp)


# Authentication configuration

@login_manager.user_loader
def load_user(user_id: str) -> User | None:

    try:
        user_uuid: UUID = UUID(user_id)

    except (ValueError, TypeError):
        return None

    user: User | None = db.session.get(User, user_uuid)

    if user is None or not user.is_active:
        return None

    return user

@login_manager.unauthorized_handler
def unauthorized() -> ResponseReturnValue:

    lang: str = (request.view_args or {}).get("lang", "en")

    if lang not in ("en", "fa"):
        abort(404)

    return redirect(url_for("auth.login", lang=lang))


# Public routes

@app.route("/")
def index() -> ResponseReturnValue:

    return redirect(url_for("home", lang="en"))


@app.route("/<lang>/")
@cache.cached(timeout=60)
def home(lang: str) -> ResponseReturnValue:

    if lang not in ("en", "fa"):
        abort(404)

    return render_template(
        "home.html",
        lang=lang,
    )


# Application entry point

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5001,
        debug=False,
    )

