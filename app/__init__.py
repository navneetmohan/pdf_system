"""
PDF Search & Management System
Production-grade Flask application with SQLite FTS5, background jobs, and security hardening.
"""
import logging
import os
from flask import Flask, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix
from .config import Config
from .extensions import db, limiter
from .utils.auth import verify_csrf
from .utils.logging_config import configure_logging


def create_app(config_object: Config = None) -> Flask:
    """Application factory pattern."""
    app = Flask(__name__, template_folder="../templates", static_folder="../static")

    # Load config
    cfg = config_object or Config()
    app.config.from_object(cfg)

    # Configure structured logging early
    configure_logging(app)

    # Initialize extensions
    db.init_app(app)
    limiter.init_app(app)

    # Ensure storage directories exist
    for directory in [
        app.config["UPLOAD_FOLDER"],
        app.config["TEMP_UPLOAD_FOLDER"],
        app.config["PDF_CACHE_FOLDER"],
        os.path.dirname(app.config.get("LOG_FILE", "logs/app.log")),
    ]:
        if directory:
            os.makedirs(directory, exist_ok=True)

    # Initialize DB schema and recover any jobs interrupted by a previous crash
    with app.app_context():
        db.init_schema()
        if not app.config.get("TESTING", False):
            from .services.job_service import recover_stale_processing_files
            recovered = recover_stale_processing_files()
            if recovered:
                logging.getLogger(__name__).warning(
                    "Recovered %s stale 'processing' file(s) from previous run.", recovered
                )

    # Respect reverse proxy headers (Nginx X-Forwarded-For / X-Forwarded-Proto) in production
    if app.config.get("ENV") == "production" and not app.config.get("TESTING", False):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Register blueprints
    from .api.auth import auth_bp
    from .api.files import files_bp
    from .api.search import search_bp
    from .api.categories import categories_bp
    from .views import views_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(files_bp, url_prefix="/api/files")
    app.register_blueprint(search_bp, url_prefix="/api/search")
    app.register_blueprint(categories_bp, url_prefix="/api/categories")
    app.register_blueprint(views_bp)

    # Global error handlers and security middleware
    _register_security_hooks(app)
    _register_error_handlers(app)

    logger = logging.getLogger(__name__)
    logger.info("Application initialized", extra={"env": app.config.get("ENV", "production")})

    return app


def _register_security_hooks(app: Flask):
    @app.before_request
    def _csrf_protect():
        # Protect state-changing API endpoints when a session is authenticated;
        # read-only search POST endpoints are exempt.
        if (
            request.path.startswith("/api/")
            and not request.path.startswith("/api/search/")
            and not verify_csrf()
        ):
            return jsonify({"success": False, "error": "Invalid or missing CSRF token."}), 403

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response


def _register_error_handlers(app: Flask):
    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({"success": False, "error": "Bad request."}), 400

    @app.errorhandler(401)
    def unauthorized(e):
        return jsonify({"success": False, "error": "Unauthorized."}), 401

    @app.errorhandler(403)
    def forbidden(e):
        return jsonify({"success": False, "error": "Forbidden."}), 403

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"success": False, "error": "Not found."}), 404

    @app.errorhandler(413)
    def too_large(e):
        return jsonify({"success": False, "error": "File too large."}), 413

    @app.errorhandler(429)
    def rate_limit(e):
        return jsonify({"success": False, "error": "Rate limit exceeded."}), 429

    @app.errorhandler(500)
    def internal_error(e):
        logger = logging.getLogger(__name__)
        logger.exception("Internal server error")
        return jsonify({"success": False, "error": "Internal server error."}), 500
