import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import relationship
from database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100))
    role = Column(String(20), default="CUSTOMER", nullable=False)
    phone = Column(String(20))
    google_sub = Column(String(255), unique=True, index=True, nullable=True)
    apple_sub = Column(String(255), unique=True, index=True, nullable=True)
    profile_picture_url = Column(String(500), nullable=True)
    email_verified = Column(Boolean, nullable=False, default=True, server_default="1")
    email_verification_code_hash = Column(String(64), nullable=True)
    email_verification_expires_at = Column(DateTime, nullable=True)
    email_verification_last_sent_at = Column(DateTime, nullable=True)
    email_verification_attempts = Column(Integer, nullable=False, default=0, server_default="0")
    password_reset_code_hash = Column(String(64), nullable=True)
    password_reset_expires_at = Column(DateTime, nullable=True)
    password_reset_last_sent_at = Column(DateTime, nullable=True)
    password_reset_attempts = Column(Integer, nullable=False, default=0, server_default="0")
    is_active = Column(Boolean, nullable=False, default=True, server_default="1")
    is_demo_account = Column(Boolean, nullable=False, default=False, server_default="0", index=True)
    must_change_password = Column(Boolean, nullable=False, default=False, server_default="0")
    invite_token_hash = Column(String(64), nullable=True)
    invite_expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    user_permissions = relationship(
        "UserPermission", back_populates="user", cascade="all, delete-orphan",
        foreign_keys="UserPermission.user_id",
    )

    @property
    def permissions(self):
        return [assignment.permission.key for assignment in self.user_permissions]


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True)
    name = Column(String(30), unique=True, nullable=False)
    description = Column(String(255), nullable=True)


class StaffPermission(Base):
    __tablename__ = "staff_permissions"

    id = Column(Integer, primary_key=True)
    key = Column(String(50), unique=True, nullable=False)
    label = Column(String(100), nullable=False)
    description = Column(String(255), nullable=True)
    user_permissions = relationship("UserPermission", back_populates="permission", cascade="all, delete-orphan")


class UserPermission(Base):
    __tablename__ = "user_permissions"
    __table_args__ = (UniqueConstraint("user_id", "permission_id", name="uq_user_permission"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    permission_id = Column(Integer, ForeignKey("staff_permissions.id", ondelete="CASCADE"), nullable=False)
    granted_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    granted_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="user_permissions", foreign_keys=[user_id])
    permission = relationship("StaffPermission", back_populates="user_permissions")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    actor_role = Column(String(20), nullable=True)
    action = Column(String(80), nullable=False, index=True)
    target_type = Column(String(60), nullable=False)
    target_id = Column(String(80), nullable=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True, index=True)
    transaction_id = Column(String(100), nullable=True, index=True)
    amount = Column(Float, nullable=True)
    reason = Column(Text, nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    actor = relationship("User", foreign_keys=[actor_user_id])


class SuperAdminBootstrap(Base):
    """One-time marker preventing a second initial Super Admin bootstrap."""
    __tablename__ = "super_admin_bootstrap"

    key = Column(String(40), primary_key=True, default="initial-super-admin")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    completed_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    image_url = Column(String(255), nullable=True)

    products = relationship("Product", back_populates="category")

class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    price = Column(Float, nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"))
    image_url = Column(String(255), nullable=True)
    is_available = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    category = relationship("Category", back_populates="products")
    order_items = relationship("OrderItem", back_populates="product")

class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    phone = Column(String(20))
    address = Column(String(255))
    total_orders = Column(Integer, default=0)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    orders = relationship("Order", back_populates="customer")

class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    phone = Column(String(20))
    position = Column(String(50), default="Barista")  # Barista, Cashier, Manager
    salary = Column(Float, default=0.0)
    shift = Column(String(50), default="Morning")     # Morning, Afternoon, Evening
    hire_date = Column(DateTime, default=datetime.datetime.utcnow)

class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, index=True)
    item_name = Column(String(100), nullable=False)
    category = Column(String(50), default="Beans")    # Beans, Dairy, Syrups, Cups, Packaging
    quantity = Column(Float, default=0.0)
    unit = Column(String(20), default="kg")           # kg, liters, units, packs
    min_threshold = Column(Float, default=10.0)
    cost_per_unit = Column(Float, default=0.0)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(50), unique=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    customer_name = Column(String(100))
    total_amount = Column(Float, default=0.0)
    discount_code = Column(String(40), nullable=True)
    discount_amount = Column(Float, default=0.0, nullable=False)
    financial_revision = Column(Integer, default=0, nullable=False, server_default="0")
    status = Column(String(30), default="Pending")      # Pending, Preparing, Ready, Completed, Cancelled
    payment_status = Column(String(30), default="Unpaid") # Unpaid, Paid, Refunded
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="order")

class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    product_name = Column(String(100))
    quantity = Column(Integer, default=1)
    unit_price = Column(Float, default=0.0)
    subtotal = Column(Float, default=0.0)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")

class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_positive_amount"),
        CheckConstraint("entry_type IN ('PAYMENT', 'REFUND', 'REVERSAL')", name="ck_payments_entry_type"),
    )

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"))
    amount = Column(Float, nullable=False)
    payment_method = Column(String(50), default="Cash")  # Cash, Credit Card, Mobile Banking, PromptPay
    status = Column(String(30), default="Completed")     # Completed, Pending, Failed
    transaction_id = Column(String(100), nullable=True)
    entry_type = Column(String(20), nullable=False, default="PAYMENT", server_default="PAYMENT")
    original_payment_id = Column(Integer, ForeignKey("payments.id"), nullable=True, index=True)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    actor_role = Column(String(20), nullable=True)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    order = relationship("Order", back_populates="payments")
    original_payment = relationship("Payment", remote_side=[id], foreign_keys=[original_payment_id])

