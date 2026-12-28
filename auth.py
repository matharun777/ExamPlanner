"""Login, logout, change password and the checks that run before every page."""
import hmac
import secrets
from functools import wraps

from flask import (Blueprint, abort, flash, g, redirect, render_template, request, session,
                   url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db

bp = Blueprint("auth", __name__)


@bp.before_app_request
def load_user():
    g.user = None
    if "username" in session:
        g.user = get_db().execute("""
            SELECT a.username, a.role, a.roll_no, s.name
            FROM accounts a LEFT JOIN students s ON s.roll_no = a.roll_no
            WHERE a.username = ?""", (session["username"],)).fetchone()


@bp.before_app_request
def check_form_token():
    """Every form carries a secret token, so other websites cannot send forms to us (CSRF)."""
    if "token" not in session:
        session["token"] = secrets.token_hex(16)
    if request.method == "POST":
        sent = request.form.get("token", "")
        if not hmac.compare_digest(session["token"].encode(), sent.encode()):
            abort(400)


def home_page():
    return url_for("admin.dashboard" if g.user["role"] == "admin" else "student.my_exams")


def login_required(role):
    """Use as @login_required("admin") or @login_required("student")."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("auth.login"))
            if g.user["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(home_page())
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        account = get_db().execute("SELECT * FROM accounts WHERE username = ? COLLATE NOCASE",
                                   (username,)).fetchone()
        if account and check_password_hash(account["password_hash"],
                                           request.form.get("password", "")):
            session.clear()
            session["username"] = account["username"]
            return redirect(url_for("index"))
        flash("Wrong username or password.", "error")
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@bp.route("/password", methods=["GET", "POST"])
def change_password():
    if g.user is None:
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        db = get_db()
        account = db.execute("SELECT * FROM accounts WHERE username = ?",
                             (g.user["username"],)).fetchone()
        new = request.form.get("new", "")
        if not check_password_hash(account["password_hash"], request.form.get("current", "")):
            flash("The current password is wrong.", "error")
        elif len(new) < 8:
            flash("The new password needs at least 8 characters.", "error")
        elif new != request.form.get("again", ""):
            flash("The two new passwords are not the same.", "error")
        else:
            with db:
                db.execute("UPDATE accounts SET password_hash = ? WHERE username = ?",
                           (generate_password_hash(new), g.user["username"]))
            flash("Password changed.", "success")
            return redirect(home_page())
    return render_template("password.html")
