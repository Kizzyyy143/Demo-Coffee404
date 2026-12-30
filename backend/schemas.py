from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional
from datetime import date, datetime

# Token Schemas
class Token(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str
    user_id: int
    username: str
    role: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    profile_picture_url: Optional[str] = None
    email_verified: bool = True
    is_active: bool = True
    permissions: List[str] = []
    must_change_password: bool = False

class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None

# User Schemas
class UserBase(BaseModel):
    username: str
    email: EmailStr
    full_name: Optional[str] = None
    role: Optional[str] = "CUSTOMER"
    phone: Optional[str] = None

class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(min_length=12, max_length=72)
    full_name: Optional[str] = Field(default=None, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=30)

class ProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=30)

class EmailOtpRequest(BaseModel):
    email: EmailStr

class EmailOtpVerify(EmailOtpRequest):
    code: str = Field(pattern=r"^\d{6}$")

class PasswordResetConfirm(EmailOtpVerify):
    new_password: str = Field(min_length=12, max_length=72)

class AuthMessage(BaseModel):
    message: str

class UserLogin(BaseModel):
    username: str
    password: str

class SocialLoginRequest(BaseModel):
    id_token: str

class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=4096)

class GoogleCodeExchangeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=2048)

class UserResponse(UserBase):
    id: int
    profile_picture_url: Optional[str] = None
    created_at: datetime
    email_verified: bool = True
    is_active: bool = True
    permissions: List[str] = []
    must_change_password: bool = False

    class Config:
        from_attributes = True

class StaffCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=12, max_length=72)
    confirm_password: str = Field(min_length=12, max_length=72)
    phone: Optional[str] = Field(default=None, max_length=30)
    permissions: List[str] = []
    is_active: bool = True

class AdminCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=12, max_length=72)
    confirm_password: str = Field(min_length=12, max_length=72)
    phone: Optional[str] = Field(default=None, max_length=30)
    is_active: bool = True

class AdminUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=30)
    is_active: Optional[bool] = None

class StaffUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=30)
    is_active: Optional[bool] = None
    permissions: Optional[List[str]] = None

class StaffResponse(BaseModel):
    id: int
    username: str
    email: EmailStr
    full_name: Optional[str] = None
    phone: Optional[str] = None
    role: str
    is_active: bool
    email_verified: bool
    must_change_password: bool = False
    permissions: List[str] = []
    created_at: datetime

class StaffInviteAccept(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(min_length=12, max_length=72)

class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=12, max_length=72)
    confirm_password: str = Field(min_length=12, max_length=72)

class StaffPasswordReset(BaseModel):
    password: str = Field(min_length=12, max_length=72)
    confirm_password: str = Field(min_length=12, max_length=72)

class PermissionResponse(BaseModel):
    key: str
    label: str
    description: Optional[str] = None

class AuditLogResponse(BaseModel):
    id: int
    actor_user_id: Optional[int] = None
    actor_username: Optional[str] = None
    actor_role: Optional[str] = None
    action: str
    target_type: str
    target_id: Optional[str] = None
    order_id: Optional[int] = None
    transaction_id: Optional[str] = None
    amount: Optional[float] = None
    reason: Optional[str] = None
    details: Optional[str] = None
    created_at: datetime

class SystemSettingsResponse(BaseModel):
    app_environment: str
    google_oauth_enabled: bool
    email_delivery_enabled: bool
    role_names: List[str]
    staff_permissions: List[str]
    hero_image_url: Optional[str] = None
    approach_image_url: Optional[str] = None


class SystemHeroImageUpdate(BaseModel):
    image_url: str = Field(min_length=1, max_length=500)


class PublicSiteSettingsResponse(BaseModel):
    hero_image_url: Optional[str] = None
    approach_image_url: Optional[str] = None

# Category Schemas
class CategoryBase(BaseModel):
    name: str
    description: Optional[str] = None
    image_url: Optional[str] = None

class CategoryCreate(CategoryBase):
    pass

class CategoryResponse(CategoryBase):
    id: int

    class Config:
        from_attributes = True

# Product Schemas
class ProductBase(BaseModel):
    name: str
    description: Optional[str] = None
    price: float
    category_id: Optional[int] = None
    image_url: Optional[str] = None
    is_available: Optional[bool] = True

class ProductCreate(ProductBase):
    reason: Optional[str] = Field(default=None, max_length=500)

class ProductResponse(ProductBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

# Customer Schemas
class CustomerBase(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    address: Optional[str] = None

class CustomerCreate(CustomerBase):
    pass

class CustomerResponse(CustomerBase):
    id: int
    total_orders: int
    created_at: datetime

    class Config:
        from_attributes = True

# Employee Schemas
class EmployeeBase(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    position: Optional[str] = "Barista"
    salary: Optional[float] = 0.0
    shift: Optional[str] = "Morning"

class EmployeeCreate(EmployeeBase):
    pass

class EmployeeResponse(EmployeeBase):
    id: int
    hire_date: datetime

    class Config:
        from_attributes = True

# Inventory Schemas
class InventoryBase(BaseModel):
    item_name: str = Field(min_length=1, max_length=100)
    category: Optional[str] = Field(default="Beans", max_length=50)
    quantity: float = Field(ge=0)
    unit: Optional[str] = Field(default="kg", max_length=20)
    min_threshold: Optional[float] = Field(default=10.0, ge=0)
    cost_per_unit: Optional[float] = Field(default=0.0, ge=0)

class InventoryCreate(InventoryBase):
    pass

class InventoryResponse(InventoryBase):
    id: int
    updated_at: datetime

    class Config:
        from_attributes = True

class InventoryMovementCreate(BaseModel):
    movement_type: str = Field(pattern="^(STOCK_IN|STOCK_OUT|ADJUSTMENT)$")
    quantity: float = Field(gt=0, le=1000000)
    reason: Optional[str] = Field(default=None, max_length=500)
    idempotency_key: Optional[str] = Field(default=None, min_length=8, max_length=180)

class InventoryMovementResponse(BaseModel):
    id: int
    inventory_id: int
    order_id: Optional[int] = None
    order_item_id: Optional[int] = None
    reversal_of_id: Optional[int] = None
    movement_type: str
    quantity: float
    quantity_before: float
    quantity_after: float
    unit_cost: float
    idempotency_key: Optional[str] = None
    actor_user_id: Optional[int] = None
    actor_role: Optional[str] = None
    reason: Optional[str] = None
    created_at: datetime
    inventory_name: Optional[str] = None
    unit: Optional[str] = None

    class Config:
        from_attributes = True

class RecipeIngredientInput(BaseModel):
    inventory_id: int = Field(gt=0)
    quantity_required: float = Field(gt=0, le=100000)

class ProductRecipeUpdate(BaseModel):
    ingredients: List[RecipeIngredientInput] = Field(max_length=100)

class RecipeIngredientResponse(BaseModel):
    id: int
    product_id: int
    inventory_id: int
    inventory_name: str
    unit: str
    quantity_required: float

class InventoryAlertResponse(BaseModel):
    id: int
    item_name: str
    quantity: float
    unit: str
    min_threshold: float
    out_of_stock: bool

class ExternalExpenseCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=60)
    amount: float = Field(gt=0, le=100000000)
    payment_method: str = Field(pattern="^(Cash|Bank Transfer|Credit Card|Mobile Banking|KHQR)$")
    notes: Optional[str] = Field(default=None, max_length=1000)

class ExternalExpenseResponse(BaseModel):
    id: int
    name: str
    category: str
    amount: float
    payment_method: str
    notes: Optional[str] = None
    actor_user_id: Optional[int] = None
    actor_role: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

# Order Schemas
class OrderItemCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=100)
    size: str = Field(default="Medium", pattern="^(Small|Medium|Large)$")
    sugar: str = Field(default="100%", pattern=r"^(?:0|[1-9]\d?|1[0-4]\d|150)%$")
    beverage_type: str = Field(default="iced", pattern="^(iced|hot|frappe)$")
    extras: List[str] = Field(default_factory=list, max_length=8)

class OrderItemResponse(BaseModel):
    id: int
    product_id: Optional[int] = None
    product_name: str
    quantity: int
    unit_price: float
    subtotal: float

    class Config:
        from_attributes = True

class OrderCreate(BaseModel):
    customer_name: str
    payment_method: Optional[str] = "Cash"
    notes: Optional[str] = None
    kitchen_notes: Optional[str] = Field(default=None, max_length=1000)
    discount_code: Optional[str] = None
    sales_channel: str = Field(default="storefront", pattern="^(storefront|pos)$")
    items: List[OrderItemCreate]

class OrderQuoteRequest(BaseModel):
    items: List[OrderItemCreate] = Field(min_length=1, max_length=100)
    discount_code: Optional[str] = Field(default=None, max_length=40)

class OrderQuoteResponse(BaseModel):
    subtotal_amount: float
    discount_amount: float
    tax_amount: float
    service_charge_amount: float
    total_amount: float

class OrderUpdate(BaseModel):
    status: Optional[str] = None
    payment_status: Optional[str] = None
    reason: Optional[str] = Field(default=None, max_length=500)

class OrderItemsUpdate(BaseModel):
    items: List[OrderItemCreate] = Field(min_length=1, max_length=100)
    discount_code: Optional[str] = Field(default=None, max_length=40)
    reason: Optional[str] = Field(default=None, max_length=500)

class OrderResponse(BaseModel):
    id: int
    order_number: str
    business_date: Optional[date] = None
    queue_number: Optional[int] = None
    customer_id: Optional[int] = None
    customer_name: str
    total_amount: float
    discount_code: Optional[str] = None
    discount_amount: float = 0
    subtotal_amount: float = 0
    tax_amount: float = 0
    service_charge_amount: float = 0
    delivery_fee: float = 0
    sales_channel: str = "storefront"
    cashier_name: Optional[str] = None
    kitchen_notes: Optional[str] = None
    is_priority: bool = False
    status: str
    payment_status: str
    notes: Optional[str] = None
    created_at: datetime
    items: List[OrderItemResponse] = []

    class Config:
        from_attributes = True

class KitchenOrderItem(BaseModel):
    id: int
    product_name: str
    quantity: int

    class Config:
        from_attributes = True

class KitchenOrderResponse(BaseModel):
    id: int
    order_number: str
    business_date: Optional[date] = None
    queue_number: Optional[int] = None
    status: str
    is_priority: bool
    kitchen_notes: Optional[str] = None
    created_at: datetime
    items: List[KitchenOrderItem] = []

    class Config:
        from_attributes = True

class OrderPriorityUpdate(BaseModel):
    is_priority: bool

# Payment Schemas
class PaymentBase(BaseModel):
    order_id: int
    amount: float
    payment_method: Optional[str] = "Cash"
    status: Optional[str] = "Completed"
    transaction_id: Optional[str] = None

class PaymentCreate(PaymentBase):
    reason: Optional[str] = Field(default=None, max_length=500)

class PaymentCollect(BaseModel):
    order_id: int
    payment_method: str = "Cash"

class PaymentRefund(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    amount: Optional[float] = Field(default=None, gt=0)

class PaymentReversal(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    amount: Optional[float] = Field(default=None, gt=0)

class PaymentResponse(BaseModel):
    id: int
    order_id: int
    amount: float
    payment_method: str
    status: str
    transaction_id: Optional[str] = None
    entry_type: str = "PAYMENT"
    original_payment_id: Optional[int] = None
    actor_user_id: Optional[int] = None
    actor_role: Optional[str] = None
    reason: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

# Report Schemas
class DashboardReport(BaseModel):
    total_sales: float
    revenue_order_count: int
    total_orders: int
    total_customers: int
    total_products: int
    low_stock_count: int
    total_expenses: float = 0
    operating_expenses: float = 0
    cost_of_goods_sold: float = 0
    estimated_profit: float = 0
    recent_orders: List[OrderResponse] = []

