"""Make the API always answer in JSON, including for errors."""
from flask import jsonify
from werkzeug.exceptions import HTTPException

from app.validation import ValidationError


def register_error_handlers(app):
    @app.errorhandler(ValidationError)
    def handle_validation_error(err):
        return jsonify({'error': err.message}), 400

    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        if err.code in (404, 405):
            message = err.name.lower()  # "not found" / "method not allowed"
        else:
            message = err.description
        return jsonify({'error': message}), err.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(err):
        app.logger.exception('Unhandled error')
        return jsonify({'error': 'internal server error'}), 500
