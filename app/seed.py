from app.models import Category, Product, StockMovement, Supplier, db


def seed_sample_data():
    """Populate initial sample inventory data if the database is empty."""
    if Category.query.first() or Product.query.first():
        return

    categories = [
        Category(name="Electronics", description="Monitors, peripherals, and cables"),
        Category(name="Office Supplies", description="Paper, stationery, and desk gear"),
        Category(name="Hardware", description="Tools, fasteners, and spare parts"),
        Category(name="Packaging", description="Boxes, tape, and shipping labels"),
    ]
    suppliers = [
        Supplier(
            name="Apex Tech Wholesale",
            contact_email="orders@apextech.example",
            phone="+1-555-0142",
            notes="Primary IT and peripherals distributor",
        ),
        Supplier(
            name="Metro Supply Co.",
            contact_email="sales@metrosupply.example",
            phone="+1-555-0198",
            notes="Bulk office and packaging supplies",
        ),
    ]
    db.session.add_all(categories + suppliers)
    db.session.flush()

    sample_products = [
        Product(
            sku="ELC-1001",
            name="27-inch IPS Monitor",
            category_id=categories[0].id,
            supplier_id=suppliers[0].id,
            quantity=18,
            reorder_level=5,
            unit_price=249.99,
            unit="pcs",
            location="Aisle A-1",
            notes="1440p USB-C display",
        ),
        Product(
            sku="ELC-1002",
            name="USB-C Docking Station",
            category_id=categories[0].id,
            supplier_id=suppliers[0].id,
            quantity=4,
            reorder_level=6,
            unit_price=119.50,
            unit="pcs",
            location="Aisle A-2",
            notes="Dual HDMI + 100W PD",
        ),
        Product(
            sku="OFF-2001",
            name="A4 Copy Paper (500 Sheets)",
            category_id=categories[1].id,
            supplier_id=suppliers[1].id,
            quantity=42,
            reorder_level=10,
            unit_price=6.75,
            unit="ream",
            location="Aisle B-3",
            notes="80gsm bright white",
        ),
        Product(
            sku="PKG-3001",
            name="Corrugated Shipping Box (Medium)",
            category_id=categories[3].id,
            supplier_id=suppliers[1].id,
            quantity=0,
            reorder_level=25,
            unit_price=1.40,
            unit="pcs",
            location="Bay C-1",
            notes="14x10x8 inches",
        ),
        Product(
            sku="HRD-4001",
            name="Precision Screwdriver Set",
            category_id=categories[2].id,
            supplier_id=suppliers[0].id,
            quantity=9,
            reorder_level=4,
            unit_price=24.00,
            unit="set",
            location="Drawer D-4",
            notes="32-piece magnetic bit kit",
        ),
    ]
    db.session.add_all(sample_products)
    db.session.flush()

    for item in sample_products:
        if item.quantity > 0:
            db.session.add(
                StockMovement(
                    product_id=item.id,
                    change_amount=item.quantity,
                    previous_quantity=0,
                    new_quantity=item.quantity,
                    movement_type="IN",
                    reason="Initial inventory load",
                )
            )

    db.session.commit()
