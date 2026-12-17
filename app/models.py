from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utc_now():
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Category(db.Model):
    """Product category for grouping inventory items."""

    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    description = db.Column(db.String(255), default="", nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    products = db.relationship("Product", back_populates="category", lazy="dynamic")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
        }


class Supplier(db.Model):
    """Supplier or vendor providing inventory items."""

    __tablename__ = "suppliers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    contact_email = db.Column(db.String(120), default="", nullable=False)
    phone = db.Column(db.String(40), default="", nullable=False)
    notes = db.Column(db.Text, default="", nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    products = db.relationship("Product", back_populates="supplier", lazy="dynamic")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "contact_email": self.contact_email,
            "phone": self.phone,
            "notes": self.notes,
        }


class Product(db.Model):
    """Tracked inventory item with stock thresholds and pricing."""

    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(40), unique=True, nullable=False, index=True)
    name = db.Column(db.String(140), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id"), nullable=True)
    quantity = db.Column(db.Integer, default=0, nullable=False)
    reorder_level = db.Column(db.Integer, default=5, nullable=False)
    unit_price = db.Column(db.Float, default=0.0, nullable=False)
    unit = db.Column(db.String(30), default="pcs", nullable=False)
    location = db.Column(db.String(80), default="", nullable=False)
    notes = db.Column(db.Text, default="", nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    category = db.relationship("Category", back_populates="products")
    supplier = db.relationship("Supplier", back_populates="products")
    movements = db.relationship(
        "StockMovement",
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="StockMovement.created_at.desc()",
    )

    @property
    def stock_value(self):
        """Total monetary value of the current quantity on hand."""
        return round(self.quantity * self.unit_price, 2)

    @property
    def stock_status(self):
        """Return 'out', 'low', or 'ok' based on quantity and reorder level."""
        if self.quantity <= 0:
            return "out"
        if self.quantity <= self.reorder_level:
            return "low"
        return "ok"

    def to_dict(self):
        return {
            "id": self.id,
            "sku": self.sku,
            "name": self.name,
            "category": self.category.name if self.category else None,
            "category_id": self.category_id,
            "supplier": self.supplier.name if self.supplier else None,
            "supplier_id": self.supplier_id,
            "quantity": self.quantity,
            "reorder_level": self.reorder_level,
            "unit_price": self.unit_price,
            "unit": self.unit,
            "location": self.location,
            "notes": self.notes,
            "stock_value": self.stock_value,
            "stock_status": self.stock_status,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class StockMovement(db.Model):
    """Audit log entry recording every stock quantity change."""

    __tablename__ = "stock_movements"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    change_amount = db.Column(db.Integer, nullable=False)
    previous_quantity = db.Column(db.Integer, nullable=False)
    new_quantity = db.Column(db.Integer, nullable=False)
    movement_type = db.Column(db.String(20), nullable=False)  # IN, OUT, ADJUST
    reason = db.Column(db.String(200), default="", nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    product = db.relationship("Product", back_populates="movements")

    def to_dict(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "product_sku": self.product.sku if self.product else None,
            "product_name": self.product.name if self.product else None,
            "change_amount": self.change_amount,
            "previous_quantity": self.previous_quantity,
            "new_quantity": self.new_quantity,
            "movement_type": self.movement_type,
            "reason": self.reason,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
