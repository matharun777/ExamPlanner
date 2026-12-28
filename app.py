"""
ExamPlanner: exam timetable and seating planner.

First time:   python seed.py
Start:        python app.py
"""
import os
import sys
from datetime import date

from flask import Flask, g, redirect, render_template, session, url_for

import admin
import auth
import config
import db
import student


def create_app(database=config.DATABASE):
    app = Flask(__name__)
    app.config.update(DATABASE=database, SECRET_KEY=config.SECRET_KEY,
                      SESSION_COOKIE_SAMESITE="Lax")
    app.teardown_appcontext(db.close_db)
    app.register_blueprint(auth.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(student.bp)

    @app.template_filter("day")
    def day(value):
        """2027-01-04 becomes Mon, 4 Jan 2027"""
        d = value if isinstance(value, date) else date.fromisoformat(value)
        return f"{d:%a}, {d.day} {d:%b %Y}"

    @app.context_processor
    def common():
        return {"college": config.COLLEGE_NAME, "sessions": config.SESSIONS,
                "token": session.get("token", "")}

    @app.route("/")
    def index():
        if g.user is None:
            return redirect(url_for("auth.login"))
        return redirect(auth.home_page())

    messages = {
        400: "The form was too old. Go back, reload the page and send it again.",
        403: "Your account cannot open this page.",
        404: "This page does not exist.",
    }

    def error_page(error):
        return render_template("error.html", code=error.code, text=messages[error.code]), error.code

    for code in messages:
        app.register_error_handler(code, error_page)
    return app


if __name__ == "__main__":
    if not os.path.exists(config.DATABASE):
        sys.exit("There is no database yet. Run this first: python seed.py")
    create_app().run()
