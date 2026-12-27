"""
HTML view routes. Serve the frontend templates.
No business logic here — all data comes from the API endpoints.
"""
from flask import Blueprint, current_app, redirect, render_template, session, url_for

from .utils.auth import get_csrf_token, is_admin

views_bp = Blueprint("views", __name__)


@views_bp.app_context_processor
def inject_auth_state():
    """Expose session auth state, CSRF token, and upload config to all templates."""
    max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 32 * 1024 * 1024)
    temp_lifetime = current_app.config.get("TEMP_FILE_LIFETIME")
    temp_hours = int(temp_lifetime.total_seconds() // 3600) if temp_lifetime else 14
    return {
        "current_user_is_admin": is_admin(),
        "current_username": session.get("username"),
        "current_user_id": session.get("user_id"),
        "csrf_token": get_csrf_token(),
        "max_upload_bytes": max_bytes,
        "max_upload_mb": max(1, round(max_bytes / (1024 * 1024))),
        "temp_retention_hours": temp_hours,
    }


@views_bp.route("/")
def index():
    return render_template("home.html")


@views_bp.route("/search")
def search_page():
    return render_template("search.html")


@views_bp.route("/select")
def select_page():
    return render_template("select.html")


@views_bp.route("/upload")
def upload_page():
    if not is_admin():
        return redirect(url_for("views.login_page"))
    return render_template("upload.html")


@views_bp.route("/temp-upload")
def temp_upload_page():
    return render_template("temp_upload.html")


@views_bp.route("/login")
def login_page():
    return render_template("login.html")


@views_bp.route("/admin")
def admin_page():
    if not is_admin():
        return redirect(url_for("views.login_page"))
    return render_template("admin.html")


@views_bp.route("/delete")
def delete_page():
    if not is_admin():
        return redirect(url_for("views.login_page"))
    return render_template("delete.html")
