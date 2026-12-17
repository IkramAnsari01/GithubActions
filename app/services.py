from sqlalchemy import or_

from app.models import Category, Product, StockMovement, Supplier, db


class InventoryError(ValueError):
    """Domain validation error for inventory operations."""


def adjust_product_stock(product, mode, amount, reason=""):
    """
    Adjust product stock quantity and record a StockMovement entry.

    mode: 'in' (add amount), 'out' (subtract amount), or 'set' (set exact quantity).
    """
    if amount is None:
        raise InventoryError("Quantity amount is required.")

    try:
        amount = int(amount)
    except (TypeError, ValueError) as exc:
        raise InventoryError("Quantity must be a whole number.") from exc

    previous_qty = product.quantity
    mode = (mode or "").strip().lower()

    if mode == "in":
        if amount <= 0:
            raise InventoryError("Stock-in amount must be greater than zero.")
        new_qty = previous_qty + amount
        movement_type = "IN"
    elif mode == "out":
        if amount <= 0:
            raise InventoryError("Stock-out amount must be greater than zero.")
        if amount > previous_qty:
            raise InventoryError(
                f"Cannot remove {amount} {product.unit}; only {previous_qty} in stock."
            )
        new_qty = previous_qty - amount
        movement_type = "OUT"
    elif mode == "set":
        if amount < 0:
            raise InventoryError("Stock quantity cannot be negative.")
        new_qty = amount
        movement_type = "ADJUST"
    else:
        raise InventoryError("Invalid adjustment mode. Use 'in', 'out', or 'set'.")

    change_amount = new_qty - previous_qty
    product.quantity = new_qty

    if change_amount != 0 or mode == "set":
        movement = StockMovement(
            product_id=product.id,
            change_amount=change_amount,
            previous_quantity=previous_qty,
            new_quantity=new_qty,
            movement_type=movement_type,
            reason=(reason or "").strip() or f"Manual {movement_type.lower()} adjustment",
        )
        db.session.add(movement)

    db.session.commit()
    return product


def query_products(search="", category_id=None, supplier_id=None, status=""):
    """Return filtered Product query ordered by name."""
    query = Product.query

    search = (search or "").strip()
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                Product.name.ilike(pattern),
                Product.sku.ilike(pattern),
                Product.location.ilike(pattern),
            )
        )

    if category_id:
        query = query.filter(Product.category_id == category_id)

    if supplier_id:
        query = query.filter(Product.supplier_id == supplier_id)

    status = (status or "").strip().lower()
    if status == "out":
        query = query.filter(Product.quantity <= 0)
    elif status == "low":
        query = query.filter(Product.quantity > 0, Product.quantity <= Product.reorder_level)
    elif status == "alert":
        query = query.filter(Product.quantity <= Product.reorder_level)
    elif status == "ok":
        query = query.filter(Product.quantity > Product.reorder_level)

    return query.order_by(Product.name.asc())


def compute_dashboard_metrics():
    """Aggregate KPI summary metrics across all inventory items."""
    products = Product.query.all()
    total_skus = len(products)
    total_units = sum(p.quantity for p in products)
    total_value = round(sum(p.stock_value for p in products), 2)
    low_stock_count = sum(1 for p in products if p.stock_status == "low")
    out_of_stock_count = sum(1 for p in products if p.stock_status == "out")

    return {
        "total_skus": total_skus,
        "total_units": total_units,
        "total_value": total_value,
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
        "category_count": Category.query.count(),
        "supplier_count": Supplier.query.count(),
    }


def parse_product_payload(data, existing_product=None):
    """Validate and normalize product fields from form or JSON payload."""
    sku = (data.get("sku") or "").strip().upper()
    name = (data.get("name") or "").strip()

    if not sku:
        raise InventoryError("SKU is required.")
    if not name:
        raise InventoryError("Product name is required.")

    duplicate = Product.query.filter(Product.sku == sku).first()
    if duplicate and (existing_product is None or duplicate.id != existing_product.id):
        raise InventoryError(f"A product with SKU '{sku}' already exists.")

    try:
        quantity = int(data.get("quantity", 0) or 0)
        reorder_level = int(data.get("reorder_level", 5) or 0)
    except (TypeError, ValueError) as exc:
        raise InventoryError("Quantity and reorder level must be whole numbers.") from exc

    try:
        unit_price = float(data.get("unit_price", 0.0) or 0.0)
    except (TypeError, ValueError) as exc:
        raise InventoryError("Unit price must be a valid number.") from exc

    if quantity < 0 or reorder_level < 0 or unit_price < 0:
        raise InventoryError("Quantity, reorder level, and unit price cannot be negative.")

    def parse_optional_fk(raw_val):
        if raw_val in (None, "", "0", 0):
            return None
        try:
            return int(raw_val)
        except (TypeError, ValueError):
            return None

    return {
        "sku": sku,
        "name": name,
        "category_id": parse_optional_fk(data.get("category_id")),
        "supplier_id": parse_optional_fk(data.get("supplier_id")),
        "quantity": quantity,
        "reorder_level": reorder_level,
        "unit_price": round(unit_price, 2),
        "unit": (data.get("unit") or "pcs").strip() or "pcs",
        "location": (data.get("location") or "").strip(),
        "notes": (data.get("notes") or "").strip(),
    }
