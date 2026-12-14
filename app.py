from flask import Flask
from config import Config
from database.db import close_db, init_db
from models.product import ProductModel
from routes.auth import auth_bp
from routes.categories import categories_bp
from routes.complaints import complaints_bp
from routes.customers import customers_bp
from routes.dashboard import dashboard_bp
from routes.expenses import expenses_bp
from routes.farmer import farmer_bp
from routes.inventory import inventory_bp
from routes.payments import payments_bp
from routes.products import products_bp
from routes.purchases import purchases_bp
from routes.reports import reports_bp
from routes.sales import sales_bp
from routes.settings import settings_bp
from routes.suppliers import suppliers_bp
from utils import get_shop_settings


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    app.teardown_appcontext(close_db)

    with app.app_context():
        init_db(app)

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(suppliers_bp)
    app.register_blueprint(customers_bp)
    app.register_blueprint(purchases_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(payments_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(farmer_bp)
    app.register_blueprint(complaints_bp)

    @app.context_processor
    def inject_globals():
        try:
            settings = get_shop_settings()
            low_count = len(ProductModel.get_low_stock())
            exp_count = len(ProductModel.get_expiring_batches(int(settings.get("expiry_alert_days") or 30)))
            from database.db import get_db
            open_complaints = get_db().execute(
                "SELECT COUNT(*) AS cnt FROM complaints WHERE status != 'Resolved'"
            ).fetchone()["cnt"]
        except Exception:
            settings = {"shop_name": "SHREE RAM KRUSHI SEVA KENDRA"}
            low_count = 0
            exp_count = 0
            open_complaints = 0
        return {
            "shop_settings": settings,
            "alert_badge_count": low_count + exp_count,
            "low_stock_badge": low_count,
            "expiring_badge": exp_count,
            "open_complaints_count": open_complaints,
        }

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
