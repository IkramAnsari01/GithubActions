import csv
import io

from flask import (
    Blueprint,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.models import Category, Product, StockMovement, Supplier, db
from app.services import (
    InventoryError,
    adjust_product_stock,
    compute_dashboard_metrics,
    parse_product_payload,
    query_products,
)

web_bp = Blueprint("web", __name__)
api_bp = Blueprint("api", __name__, url_prefix="/api")


def _parse_int_param(name):
    val = request.args.get(name, "").strip()
    if not val:
        return None
    try:
        return int(val)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Web Routes
# ---------------------------------------------------------------------------


@web_bp.route("/")
def dashboard():
    search = request.args.get("q", "").strip()
    category_id = _parse_int_param("category_id")
    supplier_id = _parse_int_param("supplier_id")
    status = request.args.get("status", "").strip()

    products = query_products(
        search=search,
        category_id=category_id,
        supplier_id=supplier_id,
        status=status,
    ).all()
    metrics = compute_dashboard_metrics()
    categories = Category.query.order_by(Category.name.asc()).all()
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
    recent_movements = (
        StockMovement.query.order_by(StockMovement.created_at.desc()).limit(8).all()
    )

    return render_template(
        "dashboard.html",
        products=products,
        metrics=metrics,
        categories=categories,
        suppliers=suppliers,
        recent_movements=recent_movements,
        filters={
            "q": search,
            "category_id": category_id,
            "supplier_id": supplier_id,
            "status": status,
        },
    )


@web_bp.route("/products/new", methods=["GET", "POST"])
def create_product():
    categories = Category.query.order_by(Category.name.asc()).all()
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()

    if request.method == "POST":
        try:
            fields = parse_product_payload(request.form)
            product = Product(**fields)
            db.session.add(product)
            db.session.flush()

            if product.quantity > 0:
                db.session.add(
                    StockMovement(
                        product_id=product.id,
                        change_amount=product.quantity,
                        previous_quantity=0,
                        new_quantity=product.quantity,
                        movement_type="IN",
                        reason="Initial stock on item creation",
                    )
                )

            db.session.commit()
            flash(f"Added product '{product.name}' ({product.sku}).", "success")
            return redirect(url_for("web.dashboard"))
        except InventoryError as exc:
            db.session.rollback()
            flash(str(exc), "error")
            return render_template(
                "product_form.html",
                product=None,
                form_data=request.form,
                categories=categories,
                suppliers=suppliers,
            ), 400

    return render_template(
        "product_form.html",
        product=None,
        form_data={},
        categories=categories,
        suppliers=suppliers,
    )


@web_bp.route("/products/<int:product_id>")
def product_detail(product_id):
    product = db.get_or_404(Product, product_id)
    return render_template("product_detail.html", product=product)


@web_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
def edit_product(product_id):
    product = db.get_or_404(Product, product_id)
    categories = Category.query.order_by(Category.name.asc()).all()
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()

    if request.method == "POST":
        try:
            old_qty = product.quantity
            fields = parse_product_payload(request.form, existing_product=product)
            for key, value in fields.items():
                setattr(product, key, value)

            if product.quantity != old_qty:
                db.session.add(
                    StockMovement(
                        product_id=product.id,
                        change_amount=product.quantity - old_qty,
                        previous_quantity=old_qty,
                        new_quantity=product.quantity,
                        movement_type="ADJUST",
                        reason="Updated via product edit form",
                    )
                )

            db.session.commit()
            flash(f"Updated '{product.name}'.", "success")
            return redirect(url_for("web.product_detail", product_id=product.id))
        except InventoryError as exc:
            db.session.rollback()
            flash(str(exc), "error")
            return render_template(
                "product_form.html",
                product=product,
                form_data=request.form,
                categories=categories,
                suppliers=suppliers,
            ), 400

    return render_template(
        "product_form.html",
        product=product,
        form_data={},
        categories=categories,
        suppliers=suppliers,
    )


@web_bp.route("/products/<int:product_id>/adjust", methods=["POST"])
def adjust_stock_web(product_id):
    product = db.get_or_404(Product, product_id)
    mode = request.form.get("mode", "in")
    amount = request.form.get("amount")
    reason = request.form.get("reason", "")

    try:
        adjust_product_stock(product, mode=mode, amount=amount, reason=reason)
        flash(
            f"Stock updated for '{product.name}': now {product.quantity} {product.unit}.",
            "success",
        )
    except InventoryError as exc:
        db.session.rollback()
        flash(str(exc), "error")

    next_url = request.form.get("next") or url_for("web.dashboard")
    return redirect(next_url)


@web_bp.route("/products/<int:product_id>/delete", methods=["POST"])
def delete_product(product_id):
    product = db.get_or_404(Product, product_id)
    name = product.name
    db.session.delete(product)
    db.session.commit()
    flash(f"Deleted product '{name}'.", "success")
    return redirect(url_for("web.dashboard"))


@web_bp.route("/categories", methods=["GET", "POST"])
def manage_categories():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        description = (request.form.get("description") or "").strip()
        if not name:
            flash("Category name is required.", "error")
        elif Category.query.filter_by(name=name).first():
            flash(f"Category '{name}' already exists.", "error")
        else:
            db.session.add(Category(name=name, description=description))
            db.session.commit()
            flash(f"Category '{name}' added.", "success")
        return redirect(url_for("web.manage_categories"))

    categories = Category.query.order_by(Category.name.asc()).all()
    return render_template("categories.html", categories=categories)


@web_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
def delete_category(category_id):
    category = db.get_or_404(Category, category_id)
    if category.products.count() > 0:
        flash(
            f"Cannot delete '{category.name}' while products are assigned to it.",
            "error",
        )
    else:
        db.session.delete(category)
        db.session.commit()
        flash(f"Deleted category '{category.name}'.", "success")
    return redirect(url_for("web.manage_categories"))


@web_bp.route("/suppliers", methods=["GET", "POST"])
def manage_suppliers():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        contact_email = (request.form.get("contact_email") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        notes = (request.form.get("notes") or "").strip()
        if not name:
            flash("Supplier name is required.", "error")
        elif Supplier.query.filter_by(name=name).first():
            flash(f"Supplier '{name}' already exists.", "error")
        else:
            db.session.add(
                Supplier(
                    name=name,
                    contact_email=contact_email,
                    phone=phone,
                    notes=notes,
                )
            )
            db.session.commit()
            flash(f"Supplier '{name}' added.", "success")
        return redirect(url_for("web.manage_suppliers"))

    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
    return render_template("suppliers.html", suppliers=suppliers)


@web_bp.route("/suppliers/<int:supplier_id>/delete", methods=["POST"])
def delete_supplier(supplier_id):
    supplier = db.get_or_404(Supplier, supplier_id)
    if supplier.products.count() > 0:
        flash(
            f"Cannot delete '{supplier.name}' while products are linked to it.",
            "error",
        )
    else:
        db.session.delete(supplier)
        db.session.commit()
        flash(f"Deleted supplier '{supplier.name}'.", "success")
    return redirect(url_for("web.manage_suppliers"))


@web_bp.route("/movements")
def movement_history():
    movements = (
        StockMovement.query.order_by(StockMovement.created_at.desc()).limit(150).all()
    )
    return render_template("movements.html", movements=movements)


@web_bp.route("/export.csv")
def export_csv():
    products = query_products(
        search=request.args.get("q", ""),
        category_id=_parse_int_param("category_id"),
        supplier_id=_parse_int_param("supplier_id"),
        status=request.args.get("status", ""),
    ).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "SKU",
            "Name",
            "Category",
            "Supplier",
            "Quantity",
            "Unit",
            "Reorder Level",
            "Unit Price",
            "Stock Value",
            "Status",
            "Location",
        ]
    )
    for p in products:
        writer.writerow(
            [
                p.sku,
                p.name,
                p.category.name if p.category else "",
                p.supplier.name if p.supplier else "",
                p.quantity,
                p.unit,
                p.reorder_level,
                f"{p.unit_price:.2f}",
                f"{p.stock_value:.2f}",
                p.stock_status.upper(),
                p.location,
            ]
        )

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=inventory_export.csv"},
    )


# ---------------------------------------------------------------------------
# JSON REST API
# ---------------------------------------------------------------------------


@api_bp.route("/products", methods=["GET"])
def api_list_products():
    products = query_products(
        search=request.args.get("q", ""),
        category_id=_parse_int_param("category_id"),
        supplier_id=_parse_int_param("supplier_id"),
        status=request.args.get("status", ""),
    ).all()
    return jsonify({"items": [p.to_dict() for p in products], "count": len(products)})


@api_bp.route("/products", methods=["POST"])
def api_create_product():
    payload = request.get_json(silent=True) or {}
    try:
        fields = parse_product_payload(payload)
        product = Product(**fields)
        db.session.add(product)
        db.session.flush()
        if product.quantity > 0:
            db.session.add(
                StockMovement(
                    product_id=product.id,
                    change_amount=product.quantity,
                    previous_quantity=0,
                    new_quantity=product.quantity,
                    movement_type="IN",
                    reason="Initial stock via API",
                )
            )
        db.session.commit()
        return jsonify(product.to_dict()), 201
    except InventoryError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/products/<int:product_id>", methods=["GET"])
def api_get_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({"error": "Product not found."}), 404
    return jsonify(product.to_dict())


@api_bp.route("/products/<int:product_id>", methods=["PUT", "PATCH"])
def api_update_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({"error": "Product not found."}), 404

    payload = request.get_json(silent=True) or {}
    merged = {
        "sku": payload.get("sku", product.sku),
        "name": payload.get("name", product.name),
        "category_id": payload.get("category_id", product.category_id),
        "supplier_id": payload.get("supplier_id", product.supplier_id),
        "quantity": payload.get("quantity", product.quantity),
        "reorder_level": payload.get("reorder_level", product.reorder_level),
        "unit_price": payload.get("unit_price", product.unit_price),
        "unit": payload.get("unit", product.unit),
        "location": payload.get("location", product.location),
        "notes": payload.get("notes", product.notes),
    }

    try:
        old_qty = product.quantity
        fields = parse_product_payload(merged, existing_product=product)
        for key, value in fields.items():
            setattr(product, key, value)
        if product.quantity != old_qty:
            db.session.add(
                StockMovement(
                    product_id=product.id,
                    change_amount=product.quantity - old_qty,
                    previous_quantity=old_qty,
                    new_quantity=product.quantity,
                    movement_type="ADJUST",
                    reason="Updated via API",
                )
            )
        db.session.commit()
        return jsonify(product.to_dict())
    except InventoryError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/products/<int:product_id>", methods=["DELETE"])
def api_delete_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({"error": "Product not found."}), 404
    db.session.delete(product)
    db.session.commit()
    return jsonify({"deleted": True, "id": product_id})


@api_bp.route("/products/<int:product_id>/adjust", methods=["POST"])
def api_adjust_stock(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({"error": "Product not found."}), 404

    payload = request.get_json(silent=True) or {}
    try:
        adjust_product_stock(
            product,
            mode=payload.get("mode", "in"),
            amount=payload.get("amount"),
            reason=payload.get("reason", ""),
        )
        return jsonify(product.to_dict())
    except InventoryError as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 400


@web_bp.route("/health", methods=["GET"])
def health_check():
    """Lightweight liveness/readiness endpoint for container health checks."""
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return jsonify({"status": "error", "database": "unreachable"}), 503
    return jsonify({"status": "ok", "database": "ok"}), 200


@api_bp.route("/summary", methods=["GET"])
def api_summary():
    return jsonify(compute_dashboard_metrics())
