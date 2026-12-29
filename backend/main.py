import os
import json
import jwt as pyjwt
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=False)

from database import engine, Base, SessionLocal
from demo_mode import disable_demo_accounts_in_production
from migrations import migrate_existing_schema
import models
from auth import JWT_ALGORITHM, JWT_SECRET_KEY
from commands.create_super_admin import ensure_rbac_catalog
from routers import (
    auth,
    products,
    categories,
    orders,
    customers,
    employees,
    inventory,
    payments,
    reports,
    admin,
    expenses,
)

migrate_existing_schema(engine)

# Initialize database schema
Base.metadata.create_all(bind=engine)
# Run additive migrations again after new tables are created so database guards are installed.
migrate_existing_schema(engine)

if os.getenv("APP_ENV", "development").strip().lower() in {"prod", "production"}:
    production_db = SessionLocal()
    try:
        disable_demo_accounts_in_production(production_db)
    finally:
        production_db.close()

app = FastAPI(
    title="Coffee Shop API",
    description="Full-featured RESTful backend API for Coffee Shop management system",
    version="1.0.0"
)


@app.middleware("http")
async def audit_staff_mutations(request, call_next):
    response = await call_next(request)
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"} or not (200 <= response.status_code < 300):
        return response
    path = request.url.path
    if path.startswith("/api/admin/"):
        return response  # Staff-management endpoints write richer audit entries themselves.
    if path.startswith("/api/payments/") or path.startswith("/api/orders/") or path.startswith("/api/products/"):
        return response  # Financial/order/product mutations create structured domain audit events.
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        return response
    try:
        payload = pyjwt.decode(authorization[7:].strip(), JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM], options={"require": ["exp", "sub"]})
        username = payload.get("sub")
    except pyjwt.PyJWTError:
        return response
    if not username:
        return response
    db = SessionLocal()
    try:
        actor = db.query(models.User).filter(models.User.username == username, models.User.is_active.is_(True)).first()
        if actor and actor.role in {"STAFF", "ADMIN", "SUPER_ADMIN"}:
            db.add(models.AuditLog(
                actor_user_id=actor.id,
                actor_role=actor.role,
                action=f"{request.method.lower()}.{path.removeprefix('/api/').replace('/', '.')} ".strip(),
                target_type=path.removeprefix("/api/").split("/", 1)[0],
                target_id=path.removeprefix("/api/").rsplit("/", 1)[-1] if path.count("/") > 2 else None,
                details=json.dumps({"method": request.method, "path": path}),
            ))
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
    return response

# CORS Configuration
origins = [origin.strip() for origin in os.getenv(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
).split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount uploads directory for product images
uploads_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(uploads_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")

# Include Routers
app.include_router(auth.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.include_router(categories.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(customers.router, prefix="/api")
app.include_router(employees.router, prefix="/api")
app.include_router(inventory.router, prefix="/api")
app.include_router(payments.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(expenses.router, prefix="/api")

@app.on_event("startup")
def seed_initial_data():
    db = SessionLocal()
    try:
        ensure_rbac_catalog(db)
        db.commit()

        # Seed store data independently; never create a public or default administrator.
        if db.query(models.Category).count() == 0:
            # Seed Categories
            cat_coffee = models.Category(name="Espresso & Coffee", description="Rich aromatic brewed coffee and espresso drinks")
            cat_tea = models.Category(name="Teas & Matcha", description="Organic ceremonial grade matchas and fragrant teas")
            cat_pastry = models.Category(name="Bakery & Pastries", description="Freshly baked artisan croissants and treats")
            db.add_all([cat_coffee, cat_tea, cat_pastry])
            db.flush()

            # Seed Products
            sample_products = [
                models.Product(name="Signature Espresso", description="Dark roast with notes of caramel and dark chocolate", price=3.50, category_id=cat_coffee.id, image_url="/images/coffee-1.png", is_available=True),
                models.Product(name="Vanilla Latte", description="Silky steamed milk poured over rich espresso with vanilla syrup", price=4.75, category_id=cat_coffee.id, image_url="/images/coffee-2.png", is_available=True),
                models.Product(name="Iced Americano", description="Crisp chilled espresso with cold filtered water", price=4.00, category_id=cat_coffee.id, image_url="/images/coffee-3.png", is_available=True),
                models.Product(name="Ceremonial Iced Matcha", description="Uji Kyoto ceremonial matcha with choice of fresh oat or dairy milk", price=5.25, category_id=cat_tea.id, image_url="/images/matcha.png", is_available=True),
                models.Product(name="Classic Brown Sugar Milk Tea", description="Black tea brew, creamy milk, and chewy brown sugar pearls", price=4.95, category_id=cat_tea.id, image_url="/images/milk-tea.png", is_available=True),
            ]
            db.add_all(sample_products)

            # Seed Inventory
            sample_inventory = [
                models.Inventory(item_name="Arabica Espresso Beans", category="Beans", quantity=25.0, unit="kg", min_threshold=10.0, cost_per_unit=18.0),
                models.Inventory(item_name="Whole Milk", category="Dairy", quantity=40.0, unit="liters", min_threshold=15.0, cost_per_unit=2.5),
                models.Inventory(item_name="Oat Milk Barista Edition", category="Dairy", quantity=20.0, unit="liters", min_threshold=8.0, cost_per_unit=3.8),
                models.Inventory(item_name="Uji Matcha Powder", category="Tea", quantity=5.0, unit="kg", min_threshold=2.0, cost_per_unit=45.0),
                models.Inventory(item_name="Eco Takeout Cups 12oz", category="Packaging", quantity=350.0, unit="units", min_threshold=100.0, cost_per_unit=0.25),
            ]
            db.add_all(sample_inventory)

            # Seed employee roster records; these are not login accounts.
            sample_employees = [
                models.Employee(name="Alex River", email="alex@coffeeshop.com", phone="082-111-2233", position="Store Manager", salary=3500.0, shift="Morning"),
                models.Employee(name="Sam Taylor", email="sam@coffeeshop.com", phone="083-444-5566", position="Lead Barista", salary=2800.0, shift="Morning"),
                models.Employee(name="Jordan Lee", email="jordan@coffeeshop.com", phone="084-777-8899", position="Barista", salary=2400.0, shift="Afternoon"),
            ]
            db.add_all(sample_employees)

            # Seed Customer
            sample_customer = models.Customer(
                name="Emily Watson",
                email="emily@example.com",
                phone="089-999-0000",
                address="123 Coffee Ave, Suite 4B",
                total_orders=1
            )
            db.add(sample_customer)

            db.commit()
    except Exception as e:
        db.rollback()
        print(f"Startup seed notice: {e}")
    finally:
        db.close()

@app.get("/")
def root():
    return {
        "name": "Coffee Shop API",
        "status": "online",
        "version": "1.0.0",
        "docs_url": "/docs"
    }

@app.get("/api/health")
def health_check():
    return {"status": "ok"}

