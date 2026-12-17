from flask import Flask

from app.models import db
from app.routes import api_bp, web_bp
from app.seed import seed_sample_data
from config import Config


def create_app(config_class=Config, seed_data=True):
    """Application factory creating and configuring the Flask inventory app."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)

    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)

    with app.app_context():
        db.create_all()
        if seed_data and not app.config.get("TESTING"):
            seed_sample_data()

    return app
