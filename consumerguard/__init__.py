import os
from datetime import timedelta
from pathlib import Path
from secrets import token_hex

from dotenv import load_dotenv
from flask import Flask, render_template, request
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from .models import User, db

login = LoginManager()
login.login_view = "main.sign_in"
csrf = CSRFProtect()


@login.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id)) if user_id.isdecimal() else None


def create_app(config=None):
    root = Path(__file__).resolve().parent.parent
    load_dotenv(root / ".env")
    app = Flask(__name__, instance_path=str(root / "instance"))
    Path(app.instance_path).mkdir(exist_ok=True)
    secret = os.getenv("SECRET_KEY")
    if os.getenv("COOKIE_SECURE") == "1" and not secret:
        raise RuntimeError("Set SECRET_KEY before enabling secure cookies.")
    app.config.update(
        SECRET_KEY=secret or token_hex(32),
        SQLALCHEMY_DATABASE_URI="sqlite:///consumerguard.sqlite3",
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
        MAX_FORM_MEMORY_SIZE=128 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    )
    app.config.update(config or {})
    db.init_app(app)
    login.init_app(app)
    csrf.init_app(app)

    from .routes import main

    app.register_blueprint(main)
    app.jinja_env.globals['zip_options'] = lambda options: zip(options, options)
    with app.app_context():
        db.create_all()

    @app.template_filter("rupees")
    def rupees(paise):
        return f"₹{paise // 100:,}.{paise % 100:02d}"

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; "
            "style-src 'self'; img-src 'self' data:; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    def error(exc):
        db.session.rollback()
        titles = {400: "We couldn't process that request", 404: "Page not found",
                  413: "That upload is too large", 500: "Something went wrong"}
        return render_template("error.html", code=exc.code, title=titles[exc.code]), exc.code

    for code in (400, 404, 413, 500):
        app.register_error_handler(code, error)
    return app
