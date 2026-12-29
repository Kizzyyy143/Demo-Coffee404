from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional
from datetime import datetime

# Token Schemas
class Token(BaseModel):
    access_token: str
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
    password: str = Field(min_length=8, max_length=72)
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
    new_password: str = Field(min_length=8, max_length=72)

class AuthMessage(BaseModel):
    message: str

class UserLogin(BaseModel):
    username: str
    password: str

class SocialLoginRequest(BaseModel):
    id_token: str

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
    password: str = Field(min_length=8, max_length=72)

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
    item_name: str
    category: Optional[str] = "Beans"
    quantity: float
    unit: Optional[str] = "kg"
    min_threshold: Optional[float] = 10.0
    cost_per_unit: Optional[float] = 0.0

class InventoryCreate(InventoryBase):
    pass

class InventoryResponse(InventoryBase):
    id: int
    updated_at: datetime

    class Config:
        from_attributes = True

# Order Schemas
class OrderItemCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=100)
    size: str = Field(default="Medium", pattern="^(Small|Medium|Large)$")
    sugar: str = Field(default="100%", pattern=r"^(?:0|[1-9]\d?|1[0-4]\d|150)%$")
    beverage_type: str = Field(default="iced", pattern="^(iced|hot|frappe)$")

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
    discount_code: Optional[str] = None
    items: List[OrderItemCreate]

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
    customer_id: Optional[int] = None
    customer_name: str
    total_amount: float
    discount_code: Optional[str] = None
    discount_amount: float = 0
    status: str
    payment_status: str
    notes: Optional[str] = None
    created_at: datetime
    items: List[OrderItemResponse] = []

    class Config:
        from_attributes = True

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
    recent_orders: List[OrderResponse] = []

