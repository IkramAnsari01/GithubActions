import pytest

from app import create_app
from app.models import Category, Product, StockMovement, Supplier, db
from config import TestConfig


@pytest.fixture()
def app():
    app = create_app(config_class=TestConfig, seed_data=False)
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def test_dashboard_and_empty_metrics(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"Inventory Overview" in resp.data

    summary = client.get("/api/summary").get_json()
    assert summary["total_skus"] == 0
    assert summary["total_units"] == 0
    assert summary["total_value"] == 0


def test_create_edit_delete_product_web(client, app):
    with app.app_context():
        cat = Category(name="Electronics")
        sup = Supplier(name="TechCorp")
        db.session.add_all([cat, sup])
        db.session.commit()
        cat_id, sup_id = cat.id, sup.id

    resp = client.post(
        "/products/new",
        data={
            "sku": "elc-001",
            "name": "Mechanical Keyboard",
            "category_id": str(cat_id),
            "supplier_id": str(sup_id),
            "quantity": "10",
            "reorder_level": "3",
            "unit_price": "89.50",
            "unit": "pcs",
            "location": "Shelf A1",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Mechanical Keyboard" in resp.data
    assert b"ELC-001" in resp.data

    with app.app_context():
        product = Product.query.filter_by(sku="ELC-001").first()
        assert product is not None
        assert product.stock_value == 895.0
        assert product.stock_status == "ok"
        assert StockMovement.query.filter_by(product_id=product.id).count() == 1
        pid = product.id

    # Duplicate SKU rejected
    dup = client.post(
        "/products/new",
        data={"sku": "ELC-001", "name": "Duplicate Item"},
    )
    assert dup.status_code == 400
    assert b"already exists" in dup.data

    # Edit product
    edit_resp = client.post(
        f"/products/{pid}/edit",
        data={
            "sku": "ELC-001",
            "name": "Mechanical Keyboard Pro",
            "category_id": str(cat_id),
            "supplier_id": str(sup_id),
            "quantity": "2",
            "reorder_level": "3",
            "unit_price": "99.00",
            "unit": "pcs",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert b"Mechanical Keyboard Pro" in edit_resp.data
    assert b"Low Stock" in edit_resp.data

    # Delete product
    del_resp = client.post(f"/products/{pid}/delete", follow_redirects=True)
    assert del_resp.status_code == 200
    with app.app_context():
        assert db.session.get(Product, pid) is None


def test_stock_adjustments_and_guards(client, app):
    with app.app_context():
        item = Product(sku="HRD-10", name="Hammer", quantity=5, reorder_level=2, unit_price=15.0)
        db.session.add(item)
        db.session.commit()
        pid = item.id

    # Stock in +4 -> 9
    r1 = client.post(
        f"/products/{pid}/adjust",
        data={"mode": "in", "amount": "4", "reason": "Restock"},
        follow_redirects=True,
    )
    assert r1.status_code == 200

    # Stock out -7 -> 2 (low stock)
    r2 = client.post(
        f"/products/{pid}/adjust",
        data={"mode": "out", "amount": "7", "reason": "Order #12"},
        follow_redirects=True,
    )
    assert r2.status_code == 200

    # Prevent negative stock out
    r3 = client.post(
        f"/products/{pid}/adjust",
        data={"mode": "out", "amount": "5", "reason": "Too much"},
        follow_redirects=True,
    )
    assert b"Cannot remove 5" in r3.data

    with app.app_context():
        refreshed = db.session.get(Product, pid)
        assert refreshed.quantity == 2
        assert refreshed.stock_status == "low"
        assert len(refreshed.movements) == 2


def test_rest_api_crud_and_filtering(client):
    create_resp = client.post(
        "/api/products",
        json={
            "sku": "API-100",
            "name": "Ethernet Cable",
            "quantity": 0,
            "reorder_level": 5,
            "unit_price": 4.5,
            "location": "Bin 9",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.get_json()
    pid = created["id"]
    assert created["stock_status"] == "out"

    # Adjust via API
    adj_resp = client.post(
        f"/api/products/{pid}/adjust",
        json={"mode": "set", "amount": 12, "reason": "Cycle count"},
    )
    assert adj_resp.status_code == 200
    assert adj_resp.get_json()["quantity"] == 12
    assert adj_resp.get_json()["stock_status"] == "ok"

    # Filter list via API
    list_resp = client.get("/api/products?q=Ethernet&status=ok")
    assert list_resp.status_code == 200
    assert list_resp.get_json()["count"] == 1

    # CSV export
    csv_resp = client.get("/export.csv")
    assert csv_resp.status_code == 200
    assert b"API-100,Ethernet Cable" in csv_resp.data

    # Delete via API
    del_resp = client.delete(f"/api/products/{pid}")
    assert del_resp.status_code == 200
    assert client.get(f"/api/products/{pid}").status_code == 404


def test_category_supplier_protection(client, app):
    with app.app_context():
        cat = Category(name="Tools")
        sup = Supplier(name="BuildIt")
        db.session.add_all([cat, sup])
        db.session.flush()
        db.session.add(Product(sku="TLS-1", name="Wrench", category_id=cat.id, supplier_id=sup.id))
        db.session.commit()
        cid, sid = cat.id, sup.id

    c_resp = client.post(f"/categories/{cid}/delete", follow_redirects=True)
    assert b"Cannot delete" in c_resp.data

    s_resp = client.post(f"/suppliers/{sid}/delete", follow_redirects=True)
    assert b"Cannot delete" in s_resp.data


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "database": "ok"}
