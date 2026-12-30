import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from typing import List

from database import get_db
import models
import schemas
from auth import get_current_user, get_optional_user, get_user_permission_keys, require_permission

router = APIRouter(prefix="/orders", tags=["Orders"])
PROMO_RULES = {
    "WELCOME10": (10, 0),
    "COFFEE15": (15, 10),
    "SWEET20": (20, 20),
}
ALLOWED_ORDER_STATUSES = {"Pending", "New", "Accepted", "Preparing", "Ready", "Completed", "Cancelled"}
KITCHEN_NEXT_STATUS = {"New": "Accepted", "Accepted": "Preparing", "Preparing": "Ready", "Ready": "Completed"}
POS_EXTRAS = {"extra espresso": 0.75, "oat milk": 0.50, "pearls": 0.75, "vanilla": 0.50}
try:
    BUSINESS_TIMEZONE = ZoneInfo("Asia/Phnom_Penh")
except ZoneInfoNotFoundError:
    BUSINESS_TIMEZONE = timezone(timedelta(hours=7), name="Asia/Phnom_Penh")


def _allocate_daily_queue_number(db: Session, business_date=None) -> int:
    business_date = business_date or datetime.now(BUSINESS_TIMEZONE).date()
    counter = models.DailyQueueCounter
    statement = sqlite_insert(counter).values(business_date=business_date, last_queue_number=1)
    statement = statement.on_conflict_do_update(
        index_elements=[counter.business_date],
        set_={"last_queue_number": counter.last_queue_number + 1},
    )
    db.execute(statement)
    db.flush()
    return db.query(counter.last_queue_number).filter(counter.business_date == business_date).scalar()


def _configured_rate(name: str) -> float:
    try:
        value = float(os.getenv(name, "0") or 0)
    except (TypeError, ValueError):
        value = 0.0
    return max(0.0, min(100.0, value))


def _audit(db: Session, actor: models.User, action: str, order: models.Order, details=None):
    details = details or {}
    latest_payment = db.query(models.Payment).filter(models.Payment.order_id == order.id).order_by(models.Payment.created_at.desc()).first()
    reason = details.get("reason") if isinstance(details, dict) else None
    amount = details.get("amount", order.total_amount) if isinstance(details, dict) else order.total_amount
    db.add(models.AuditLog(
        actor_user_id=actor.id,
        actor_role=actor.role,
        action=action,
        target_type="order",
        target_id=str(order.id),
        order_id=order.id,
        transaction_id=latest_payment.transaction_id if latest_payment else None,
        amount=round(float(amount), 2) if amount is not None else None,
        reason=reason,
        details=json.dumps(details, ensure_ascii=False, sort_keys=True),
    ))


def _audit_order_change(db: Session, actor: models.User, action: str, order: models.Order, previous_total: float, reason: str | None = None):
    latest_payment = db.query(models.Payment).filter(models.Payment.order_id == order.id).order_by(models.Payment.created_at.desc()).first()
    details = {
        "actor_user_id": actor.id,
        "actor_role": actor.role,
        "action": action,
        "previous_amount": round(previous_total, 2),
        "amount": round(float(order.total_amount), 2),
        "order_id": order.id,
        "transaction_id": latest_payment.transaction_id if latest_payment else None,
        "reason": reason,
    }
    db.add(models.AuditLog(
        actor_user_id=actor.id,
        actor_role=actor.role,
        action=action,
        target_type="order",
        target_id=str(order.id),
        order_id=order.id,
        transaction_id=latest_payment.transaction_id if latest_payment else None,
        amount=round(float(order.total_amount), 2),
        reason=reason,
        details=json.dumps(details, ensure_ascii=False, sort_keys=True),
    ))


def _audit_financial(db: Session, actor: models.User | None, actor_role: str, action: str, payment: models.Payment, reason: str | None = None):
    details = {
        "actor_user_id": actor.id if actor else None,
        "actor_role": actor_role,
        "action": action,
        "amount": round(float(payment.amount), 2),
        "order_id": payment.order_id,
        "transaction_id": payment.transaction_id,
        "reason": reason,
    }
    db.add(models.AuditLog(
        actor_user_id=actor.id if actor else None,
        actor_role=actor_role,
        action=action,
        target_type="payment",
        target_id=str(payment.id),
        order_id=payment.order_id,
        transaction_id=payment.transaction_id,
        amount=round(float(payment.amount), 2),
        reason=reason,
        details=json.dumps(details, ensure_ascii=False, sort_keys=True),
    ))


def _calculate_items(db: Session, items: List[schemas.OrderItemCreate]):
    priced_items = []
    for item in items:
        product = db.query(models.Product).filter(
            models.Product.id == item.product_id,
            models.Product.is_available.is_(True),
        ).first()
        if not product:
            raise HTTPException(status_code=400, detail="One or more products are unavailable")
        extras = list(dict.fromkeys(extra.strip().lower() for extra in item.extras))
        if any(extra not in POS_EXTRAS for extra in extras):
            raise HTTPException(status_code=400, detail="One or more selected add-ons are unavailable")
        size_adjustment = {"Small": -0.50, "Medium": 0.0, "Large": 0.75}[item.size]
        beverage_adjustment = 0.50 if item.beverage_type == "frappe" else 0.0
        extras_adjustment = sum(POS_EXTRAS[extra] for extra in extras)
        unit_price = round(max(0.0, product.price + size_adjustment + beverage_adjustment + extras_adjustment), 2)
        extras_label = f", Extras: {', '.join(extra.title() for extra in extras)}" if extras else ""
        item_name = f"{product.name} ({item.size}, {item.sugar} sugar, {item.beverage_type.title()}{extras_label})"
        priced_items.append((item, product, unit_price, item_name))
    subtotal = round(sum(item.quantity * unit_price for item, _product, unit_price, _name in priced_items), 2)
    return priced_items, subtotal


def _price_total(subtotal: float, discount_code: str | None):
    discount_amount = 0.0
    normalized_code = discount_code.strip().upper() if discount_code else None
    if normalized_code:
        promo = PROMO_RULES.get(normalized_code)
        if not promo:
            raise HTTPException(status_code=400, detail="Invalid promo code")
        percent, minimum = promo
        if subtotal < minimum:
            raise HTTPException(status_code=400, detail=f"This code requires a minimum order of ${minimum:.2f}")
        discount_amount = round(subtotal * percent / 100, 2)
    delivery_fee = 0 if subtotal >= 15 else 1.25
    return normalized_code, discount_amount, round(max(0, subtotal - discount_amount + delivery_fee), 2)


@router.get("/", response_model=List[schemas.OrderResponse])
def get_orders(db: Session = Depends(get_db), _staff=Depends(require_permission("manage_orders"))):
    return db.query(models.Order).order_by(models.Order.created_at.desc()).all()


@router.get("/kitchen", response_model=List[schemas.KitchenOrderResponse])
def get_kitchen_orders(db: Session = Depends(get_db), _staff=Depends(require_permission("manage_kitchen"))):
    active_statuses = {"Pending", "New", "Accepted", "Preparing", "Ready", "Completed"}
    rows = db.query(models.Order).filter(
        models.Order.payment_status == "Paid", models.Order.status.in_(active_statuses),
    ).order_by(models.Order.is_priority.desc(), models.Order.created_at.asc()).all()
    result = []
    for order in rows:
        data = schemas.KitchenOrderResponse.model_validate(order, from_attributes=True)
        if data.status == "Pending":
            data.status = "New"
        result.append(data)
    return result


@router.put("/{order_id}/priority", response_model=schemas.KitchenOrderResponse)
def update_kitchen_priority(order_id: int, request: schemas.OrderPriorityUpdate, db: Session = Depends(get_db), actor: models.User = Depends(require_permission("manage_kitchen"))):
    order = db.query(models.Order).filter(models.Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.payment_status != "Paid" or order.status in {"Cancelled", "Completed"}:
        raise HTTPException(status_code=409, detail="Only active paid kitchen orders can be prioritized")
    expected = order.financial_revision
    claimed = db.query(models.Order).filter(
        models.Order.id == order.id, models.Order.financial_revision == expected,
        models.Order.payment_status == "Paid", models.Order.status == order.status,
    ).update({models.Order.is_priority: request.is_priority,
              models.Order.financial_revision: models.Order.financial_revision + 1}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=409, detail="Order changed; refresh the kitchen screen")
    _audit(db, actor, "order.kitchen_priority_changed", order, {"is_priority": request.is_priority})
    db.commit()
    db.refresh(order)
    result = schemas.KitchenOrderResponse.model_validate(order, from_attributes=True)
    if result.status == "Pending":
        result.status = "New"
    return result


@router.put("/kitchen/{order_id}/status", response_model=schemas.KitchenOrderResponse)
def update_kitchen_order_status(order_id: int, request: schemas.OrderUpdate, db: Session = Depends(get_db), actor: models.User = Depends(require_permission("manage_kitchen"))):
    if not request.status or request.status not in KITCHEN_NEXT_STATUS.values():
        raise HTTPException(status_code=400, detail="Unsupported kitchen status")
    order = db.query(models.Order).filter(models.Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.payment_status != "Paid":
        raise HTTPException(status_code=409, detail="Kitchen can only update paid orders")
    previous_status = "New" if order.status == "Pending" else order.status
    if KITCHEN_NEXT_STATUS.get(previous_status) != request.status:
        raise HTTPException(status_code=409, detail="Order changed or is not at the expected kitchen step")
    claimed = db.query(models.Order).filter(
        models.Order.id == order.id, models.Order.payment_status == "Paid",
        models.Order.status == order.status, models.Order.financial_revision == order.financial_revision,
    ).update({models.Order.status: request.status,
              models.Order.financial_revision: models.Order.financial_revision + 1}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=409, detail="Another kitchen user updated this order; refresh and retry")
    _audit(db, actor, "order.kitchen_status_updated", order,
           {"from": previous_status, "to": request.status, "actor_role": actor.role})
    db.commit()
    db.refresh(order)
    return schemas.KitchenOrderResponse.model_validate(order, from_attributes=True)


@router.get("/mine", response_model=List[schemas.OrderResponse])
def get_my_orders(current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user.role != "CUSTOMER":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Customer account required")
    return db.query(models.Order).filter(models.Order.user_id == current_user.id).order_by(models.Order.created_at.desc()).all()


@router.post("/pos/quote", response_model=schemas.OrderQuoteResponse)
def quote_pos_order(request: schemas.OrderQuoteRequest, db: Session = Depends(get_db), actor: models.User = Depends(require_permission("manage_orders"))):
    if actor.role == "STAFF" and request.discount_code:
        raise HTTPException(status_code=403, detail="Staff cannot apply discounts")
    _priced, subtotal = _calculate_items(db, request.items)
    _code, discount_amount, _total = _price_total(subtotal, request.discount_code)
    base = max(0.0, subtotal - discount_amount)
    tax_rate = _configured_rate("POS_TAX_RATE_PERCENT")
    service_rate = _configured_rate("POS_SERVICE_CHARGE_RATE_PERCENT")
    tax_amount = round(base * tax_rate / 100, 2)
    service_amount = round(base * service_rate / 100, 2)
    return schemas.OrderQuoteResponse(
        subtotal_amount=subtotal,
        discount_amount=discount_amount,
        tax_amount=tax_amount,
        service_charge_amount=service_amount,
        total_amount=round(base + tax_amount + service_amount, 2),
    )


@router.get("/{order_id}", response_model=schemas.OrderResponse)
def get_order(order_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if current_user.role != "SUPER_ADMIN" and order.user_id != current_user.id:
        if current_user.role not in {"STAFF", "ADMIN"} or (current_user.role == "STAFF" and "manage_orders" not in get_user_permission_keys(db, current_user.id)):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot access this order")
    return order


@router.post("/", response_model=schemas.OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(order_in: schemas.OrderCreate, db: Session = Depends(get_db), current_user: models.User = Depends(get_optional_user)):
    allowed_payment_methods = {"Cash", "Cash on delivery", "Credit Card", "KHQR", "Mobile Banking", "Bank Transfer"}
    if order_in.payment_method not in allowed_payment_methods:
        raise HTTPException(status_code=400, detail="Unsupported payment method")
    if not order_in.items:
        raise HTTPException(status_code=400, detail="An order must contain at least one item")
    if current_user and current_user.role == "STAFF" and "manage_orders" not in get_user_permission_keys(db, current_user.id):
        raise HTTPException(status_code=403, detail="You do not have permission to create orders")
    if order_in.sales_channel == "pos" and (not current_user or current_user.role not in {"STAFF", "ADMIN", "SUPER_ADMIN"}):
        raise HTTPException(status_code=403, detail="POS orders require an authorized cashier account")
    if order_in.sales_channel == "pos" and current_user.role == "STAFF" and "manage_orders" not in get_user_permission_keys(db, current_user.id):
        raise HTTPException(status_code=403, detail="You do not have permission to use the POS")
    if current_user and current_user.role == "STAFF" and order_in.discount_code:
        raise HTTPException(status_code=403, detail="Staff cannot apply discounts")

    try:
        # SQLite serializes writers. Acquiring the write reservation before pricing
        # prevents simultaneous orders from upgrading stale read transactions.
        db.commit()
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    except Exception:
        db.rollback()
        raise HTTPException(status_code=503, detail="Order creation is busy. Please retry.")

    priced_items, subtotal = _calculate_items(db, order_in.items)
    discount_code, discount_amount, storefront_total = _price_total(subtotal, order_in.discount_code)
    delivery_fee = round(max(0.0, storefront_total - subtotal + discount_amount), 2) if order_in.sales_channel == "storefront" else 0.0
    tax_rate = _configured_rate("POS_TAX_RATE_PERCENT") if order_in.sales_channel == "pos" else 0.0
    service_rate = _configured_rate("POS_SERVICE_CHARGE_RATE_PERCENT") if order_in.sales_channel == "pos" else 0.0
    taxable_base = max(0.0, subtotal - discount_amount)
    tax_amount = round(taxable_base * tax_rate / 100, 2)
    service_charge_amount = round(taxable_base * service_rate / 100, 2)
    total_amount = round(taxable_base + delivery_fee + tax_amount + service_charge_amount, 2)
    try:
        business_date = datetime.now(BUSINESS_TIMEZONE).date()
        queue_number = _allocate_daily_queue_number(db, business_date)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=503, detail="Could not allocate an order queue number. Please retry.")

    order = models.Order(
        order_number=f"ORD-{business_date:%Y%m%d}-{queue_number:03d}",
        business_date=business_date,
        queue_number=queue_number,
        customer_id=None,
        user_id=current_user.id if current_user else None,
        customer_name=(current_user.full_name or current_user.email) if current_user else order_in.customer_name,
        total_amount=total_amount,
        discount_code=discount_code,
        discount_amount=discount_amount,
        subtotal_amount=subtotal,
        tax_amount=tax_amount,
        service_charge_amount=service_charge_amount,
        delivery_fee=delivery_fee,
        sales_channel=order_in.sales_channel,
        status="Pending",
        payment_status="Unpaid",
        notes=order_in.notes,
        kitchen_notes=order_in.kitchen_notes,
    )
    try:
        db.add(order)
        db.flush()
        for item, product, unit_price, item_name in priced_items:
            db.add(models.OrderItem(
                order_id=order.id, product_id=product.id, product_name=item_name,
                quantity=item.quantity, unit_price=unit_price, subtotal=item.quantity * unit_price,
            ))
        pending_payment = models.Payment(
            order_id=order.id, amount=total_amount, payment_method=order_in.payment_method or "Cash",
            status="Pending", transaction_id=f"TXN-{uuid.uuid4().hex[:10].upper()}",
            entry_type="PAYMENT", actor_user_id=current_user.id if current_user else None,
            actor_role=current_user.role if current_user else "GUEST",
        )
        db.add(pending_payment)
        if current_user is not None:
            customer = db.query(models.Customer).filter(models.Customer.user_id == current_user.id).first()
            if customer:
                order.customer_id = customer.id
                customer.total_orders += 1
        db.flush()
        if discount_code:
            actor_role = current_user.role if current_user else "GUEST"
            details = {
                "actor_user_id": current_user.id if current_user else None,
                "actor_role": actor_role,
                "action": "order.discount.applied",
                "amount": discount_amount,
                "order_id": order.id,
                "transaction_id": pending_payment.transaction_id,
                "code": discount_code,
            }
            db.add(models.AuditLog(
                actor_user_id=current_user.id if current_user else None,
                actor_role=actor_role,
                action="order.discount.applied",
                target_type="order",
                target_id=str(order.id),
                order_id=order.id,
                transaction_id=pending_payment.transaction_id,
                amount=discount_amount,
                details=json.dumps(details, ensure_ascii=False, sort_keys=True),
            ))
        _audit_financial(
            db, current_user, current_user.role if current_user else "GUEST",
            "payment.intent.created", pending_payment,
        )
        db.commit()
        db.refresh(order)
        order.cashier_name = (current_user.full_name or current_user.username) if order_in.sales_channel == "pos" and current_user else None
        return order
    except Exception:
        db.rollback()
        raise


@router.put("/{order_id}/items", response_model=schemas.OrderResponse)
def update_unpaid_order_items(
    order_id: int,
    request: schemas.OrderItemsUpdate,
    db: Session = Depends(get_db),
    actor: models.User = Depends(require_permission("manage_orders")),
):
    order = db.query(models.Order).filter(models.Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if actor.role == "STAFF" and (order.payment_status != "Unpaid" or order.status in {"Cancelled", "Completed"}):
        raise HTTPException(status_code=403, detail="Staff can only edit active unpaid orders")
    if order.payment_status != "Unpaid" or order.status in {"Cancelled", "Completed"}:
        raise HTTPException(status_code=409, detail="Only active unpaid orders can be edited")

    discount_was_sent = "discount_code" in request.model_fields_set
    requested_discount = request.discount_code if discount_was_sent else order.discount_code
    if actor.role == "STAFF" and (requested_discount or order.discount_code):
        raise HTTPException(status_code=403, detail="Staff cannot apply or modify discounted orders")
    priced_items, subtotal = _calculate_items(db, request.items)
    discount_code, discount_amount, storefront_total = _price_total(subtotal, requested_discount)
    delivery_fee = round(max(0.0, storefront_total - subtotal + discount_amount), 2) if order.sales_channel != "pos" else 0.0
    tax_rate = _configured_rate("POS_TAX_RATE_PERCENT") if order.sales_channel == "pos" else 0.0
    service_rate = _configured_rate("POS_SERVICE_CHARGE_RATE_PERCENT") if order.sales_channel == "pos" else 0.0
    taxable_base = max(0.0, subtotal - discount_amount)
    tax_amount = round(taxable_base * tax_rate / 100, 2)
    service_charge_amount = round(taxable_base * service_rate / 100, 2)
    total_amount = round(taxable_base + delivery_fee + tax_amount + service_charge_amount, 2)
    try:
        # Compare-and-set protects against a payment collection committing concurrently.
        claimed = db.query(models.Order).filter(
            models.Order.id == order.id,
            models.Order.payment_status == "Unpaid",
            models.Order.status.notin_(["Cancelled", "Completed"]),
            models.Order.financial_revision == order.financial_revision,
        ).update({
            models.Order.total_amount: total_amount,
            models.Order.discount_code: discount_code,
            models.Order.discount_amount: discount_amount,
            models.Order.subtotal_amount: subtotal,
            models.Order.tax_amount: tax_amount,
            models.Order.service_charge_amount: service_charge_amount,
            models.Order.delivery_fee: delivery_fee,
            models.Order.financial_revision: models.Order.financial_revision + 1,
        }, synchronize_session=False)
        if not claimed:
            db.rollback()
            raise HTTPException(status_code=409, detail="Order status changed; reload before editing")
        old_items = db.query(models.OrderItem).filter(models.OrderItem.order_id == order.id).all()
        for old_item in old_items:
            db.delete(old_item)
        db.flush()
        for item, product, unit_price, item_name in priced_items:
            db.add(models.OrderItem(
                order_id=order.id, product_id=product.id, product_name=item_name,
                quantity=item.quantity, unit_price=unit_price, subtotal=item.quantity * unit_price,
            ))
        if discount_code and actor.role in {"ADMIN", "SUPER_ADMIN"}:
            _audit(db, actor, "order.discount.applied", order, {"code": discount_code, "amount": discount_amount})
        previous_total = float(order.total_amount)
        order.total_amount = total_amount
        order.discount_code = discount_code
        order.discount_amount = discount_amount
        prior_intent = db.query(models.Payment).filter(
            models.Payment.order_id == order.id,
            models.Payment.entry_type == "PAYMENT",
            models.Payment.status == "Pending",
        ).order_by(models.Payment.created_at.desc()).first()
        updated_intent = models.Payment(
            order_id=order.id,
            amount=total_amount,
            payment_method=prior_intent.payment_method if prior_intent else "Cash",
            status="Pending",
            transaction_id=f"TXN-{uuid.uuid4().hex[:10].upper()}",
            entry_type="PAYMENT",
            actor_user_id=actor.id,
            actor_role=actor.role,
        )
        db.add(updated_intent)
        db.flush()
        _audit_financial(db, actor, actor.role, "payment.intent.reissued", updated_intent)
        _audit_order_change(db, actor, "order.items_updated", order, previous_total)
        db.commit()
        db.expire(order, ["items"])
        return db.query(models.Order).filter(models.Order.id == order.id).first()
    except Exception:
        db.rollback()
        raise


@router.put("/{order_id}", response_model=schemas.OrderResponse)
def update_order_status(
    order_id: int,
    order_in: schemas.OrderUpdate,
    db: Session = Depends(get_db),
    staff: models.User = Depends(require_permission("manage_orders")),
):
    order = db.query(models.Order).filter(models.Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order_in.payment_status is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Payment status must be changed through payment collection or refund")
    if order_in.status is None:
        raise HTTPException(status_code=400, detail="No order status was provided")
    if order_in.status not in ALLOWED_ORDER_STATUSES:
        raise HTTPException(status_code=400, detail="Unsupported order status")
    if order_in.status == order.status:
        return order
    if order.status in {"Cancelled", "Completed"} and order_in.status != order.status:
        raise HTTPException(status_code=409, detail="Completed or cancelled orders cannot be reopened")
    previous_status = order.status
    if staff.role == "STAFF" and order_in.status != "Cancelled":
        if order.payment_status != "Paid":
            raise HTTPException(status_code=403, detail="Kitchen staff can only advance paid orders")
        current_kitchen_status = "New" if order.status == "Pending" else order.status
        if KITCHEN_NEXT_STATUS.get(current_kitchen_status) != order_in.status:
            raise HTTPException(status_code=409, detail="Order status must advance one kitchen step at a time")
    if order_in.status == "Cancelled":
        if order.payment_status == "Paid":
            raise HTTPException(status_code=403, detail="Paid orders must be refunded before cancellation")
        if staff.role in {"ADMIN", "SUPER_ADMIN"} and not (order_in.reason or "").strip():
            raise HTTPException(status_code=400, detail="A reason is required for administrator cancellation")
        if order.payment_status == "Refunded" and staff.role == "STAFF":
            raise HTTPException(status_code=403, detail="Staff cannot cancel refunded orders")
        new_status = "Cancelled"
    else:
        new_status = order_in.status
    expected_revision = order.financial_revision
    claimed = db.query(models.Order).filter(
        models.Order.id == order.id,
        models.Order.status == order.status,
        models.Order.payment_status == order.payment_status,
        models.Order.financial_revision == expected_revision,
    ).update({
        models.Order.status: new_status,
        models.Order.financial_revision: models.Order.financial_revision + 1,
    }, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=409, detail="Order status changed; reload before updating")
    db.expire(order)
    db.refresh(order)
    action = "order.cancelled" if new_status == "Cancelled" else "order.status.updated"
    details = {"from": previous_status, "to": new_status}
    if new_status == "Cancelled":
        details["reason"] = (order_in.reason or "Staff cancellation").strip()
    _audit(db, staff, action, order, details)
    db.commit()
    db.expire(order)
    db.refresh(order)
    return order


@router.delete("/{order_id}", status_code=status.HTTP_403_FORBIDDEN)
def delete_order(order_id: int, _staff=Depends(require_permission("manage_orders"))):
    raise HTTPException(status_code=403, detail="Orders are retained for financial history; cancel an eligible unpaid order instead")
