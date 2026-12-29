import json
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
import models
import schemas
from auth import get_current_manager, get_current_super_admin, require_permission
from routers.inventory import deduct_order_recipe_stock, restore_order_recipe_stock

router = APIRouter(prefix="/payments", tags=["Payments"])
ALLOWED_METHODS = {"Cash", "Cash on delivery", "Credit Card", "KHQR", "Mobile Banking", "Bank Transfer"}


def _audit_financial(db: Session, actor: models.User, action: str, payment: models.Payment, reason: str | None = None):
    details = {
        "actor_user_id": actor.id,
        "actor_role": actor.role,
        "action": action,
        "amount": round(float(payment.amount), 2),
        "order_id": payment.order_id,
        "transaction_id": payment.transaction_id,
        "original_payment_id": payment.original_payment_id,
        "reason": reason,
    }
    db.add(models.AuditLog(
        actor_user_id=actor.id,
        actor_role=actor.role,
        action=action,
        target_type="payment",
        target_id=str(payment.id),
        order_id=payment.order_id,
        transaction_id=payment.transaction_id,
        amount=round(float(payment.amount), 2),
        reason=reason,
        details=json.dumps(details, ensure_ascii=False, sort_keys=True),
    ))


def _audit_order_financial(db: Session, actor: models.User, action: str, order: models.Order, amount: float, transaction_id: str, reason: str | None = None):
    details = {
        "actor_user_id": actor.id,
        "actor_role": actor.role,
        "action": action,
        "amount": round(float(amount), 2),
        "order_id": order.id,
        "transaction_id": transaction_id,
        "reason": reason,
    }
    db.add(models.AuditLog(
        actor_user_id=actor.id, actor_role=actor.role, action=action,
        target_type="order", target_id=str(order.id), order_id=order.id,
        transaction_id=transaction_id, amount=round(float(amount), 2), reason=reason,
        details=json.dumps(details, ensure_ascii=False, sort_keys=True),
    ))


def _claim_order_revision(db: Session, order: models.Order):
    claimed = db.query(models.Order).filter(
        models.Order.id == order.id,
        models.Order.financial_revision == order.financial_revision,
    ).update({models.Order.financial_revision: models.Order.financial_revision + 1}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=409, detail="The order changed during this financial operation; reload and retry")
    db.expire(order, ["financial_revision"])


def _remaining_original_amount(db: Session, original: models.Payment) -> float:
    corrections = db.query(models.Payment).filter(
        models.Payment.original_payment_id == original.id,
        models.Payment.entry_type.in_(["REFUND", "REVERSAL"]),
        models.Payment.status == "Completed",
    ).all()
    corrected = sum(float(row.amount) for row in corrections)
    return round(max(0.0, float(original.amount) - corrected), 2)


def _update_order_settlement_state(db: Session, order: models.Order):
    entries = db.query(models.Payment).filter(
        models.Payment.order_id == order.id,
        models.Payment.status == "Completed",
    ).all()
    gross = sum(float(row.amount) for row in entries if row.entry_type == "PAYMENT")
    corrections = sum(float(row.amount) for row in entries if row.entry_type in {"REFUND", "REVERSAL"})
    order.payment_status = "Refunded" if gross - corrections <= 0.005 else "Paid"


@router.get("/", response_model=List[schemas.PaymentResponse])
def get_payments(db: Session = Depends(get_db), staff: models.User = Depends(require_permission("manage_orders"))):
    return db.query(models.Payment).order_by(models.Payment.created_at.desc()).all()


@router.post("/collect", response_model=schemas.PaymentResponse, status_code=status.HTTP_201_CREATED)
def collect_order_payment(
    payment_in: schemas.PaymentCollect,
    db: Session = Depends(get_db),
    staff: models.User = Depends(require_permission("manage_orders")),
):
    if payment_in.payment_method not in ALLOWED_METHODS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported payment method")
    order = db.query(models.Order).filter(models.Order.id == payment_in.order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status == "Cancelled" or order.payment_status == "Refunded":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cancelled or refunded orders cannot be collected")
    if order.payment_status != "Unpaid":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order has already been paid")
    claimed = db.query(models.Order).filter(
        models.Order.id == order.id,
        models.Order.payment_status == "Unpaid",
        models.Order.status != "Cancelled",
        models.Order.financial_revision == order.financial_revision,
    ).update({
        models.Order.payment_status: "Paid",
        models.Order.financial_revision: models.Order.financial_revision + 1,
    }, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order has already been paid")
    payment = models.Payment(
        order_id=order.id,
        amount=round(float(order.total_amount), 2),
        payment_method=payment_in.payment_method,
        status="Completed",
        transaction_id=f"TXN-{uuid.uuid4().hex[:10].upper()}",
        entry_type="PAYMENT",
        actor_user_id=staff.id,
        actor_role=staff.role,
    )
    try:
        deduct_order_recipe_stock(db, order, staff)
        db.add(payment)
        db.flush()
        _audit_financial(db, staff, "payment.collected", payment)
        db.commit()
        db.refresh(payment)
        return payment
    except Exception:
        db.rollback()
        raise


@router.get("/{payment_id}", response_model=schemas.PaymentResponse)
def get_payment(payment_id: int, db: Session = Depends(get_db), staff: models.User = Depends(require_permission("manage_orders"))):
    payment = db.query(models.Payment).filter(models.Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found")
    return payment


@router.post("/", response_model=schemas.PaymentResponse, status_code=status.HTTP_201_CREATED)
def create_payment(payment_in: schemas.PaymentCreate, db: Session = Depends(get_db), staff: models.User = Depends(get_current_super_admin)):
    reason = (payment_in.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(status_code=400, detail="A reason is required for a manual payment record")
    if payment_in.payment_method not in ALLOWED_METHODS:
        raise HTTPException(status_code=400, detail="Unsupported payment method")
    if payment_in.status not in {"Completed", "Pending", "Failed"}:
        raise HTTPException(status_code=400, detail="Unsupported payment status")
    if payment_in.amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be positive")
    transaction_id = payment_in.transaction_id or f"TXN-{uuid.uuid4().hex[:10].upper()}"
    if db.query(models.Payment.id).filter(models.Payment.transaction_id == transaction_id).first():
        raise HTTPException(status_code=409, detail="Transaction ID already exists")
    order = db.query(models.Order).filter(models.Order.id == payment_in.order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status == "Cancelled" or order.payment_status != "Unpaid":
        raise HTTPException(status_code=409, detail="Only active unpaid orders can receive a manual payment")
    if round(float(payment_in.amount), 2) != round(float(order.total_amount), 2):
        raise HTTPException(status_code=400, detail="Payment amount must match the current order total")
    if payment_in.status == "Completed":
        claimed = db.query(models.Order).filter(
            models.Order.id == order.id,
            models.Order.payment_status == "Unpaid",
            models.Order.status != "Cancelled",
            models.Order.financial_revision == order.financial_revision,
        ).update({
            models.Order.payment_status: "Paid",
            models.Order.financial_revision: models.Order.financial_revision + 1,
        }, synchronize_session=False)
        if not claimed:
            db.rollback()
            raise HTTPException(status_code=409, detail="Order payment state changed; reload before recording payment")
    payment = models.Payment(
        order_id=order.id,
        amount=round(float(payment_in.amount), 2),
        payment_method=payment_in.payment_method,
        status=payment_in.status,
        transaction_id=transaction_id,
        entry_type="PAYMENT",
        actor_user_id=staff.id,
        actor_role=staff.role,
        reason=reason,
    )
    try:
        if payment_in.status == "Completed":
            deduct_order_recipe_stock(db, order, staff, reason)
        db.add(payment)
        db.flush()
        _audit_financial(db, staff, "payment.manually_recorded", payment, reason)
        db.commit()
        db.refresh(payment)
        return payment
    except Exception:
        db.rollback()
        raise


def _create_correction(
    payment_id: int,
    request: schemas.PaymentRefund | schemas.PaymentReversal,
    entry_type: str,
    action: str,
    db: Session,
    actor: models.User,
):
    reason = request.reason.strip()
    if len(reason) < 3:
        raise HTTPException(status_code=400, detail="A reason is required for a financial correction")
    original = db.query(models.Payment).filter(models.Payment.id == payment_id).with_for_update().first()
    if not original:
        raise HTTPException(status_code=404, detail="Payment transaction not found")
    if original.entry_type != "PAYMENT" or original.status != "Completed":
        raise HTTPException(status_code=409, detail="Only a completed original payment can be corrected")
    order = db.query(models.Order).filter(models.Order.id == original.order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=409, detail="The associated order is not available for a financial correction")

    _claim_order_revision(db, order)
    remaining = _remaining_original_amount(db, original)
    amount = round(float(request.amount if request.amount is not None else remaining), 2)
    if amount <= 0 or amount > remaining:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Correction amount cannot exceed the remaining ${remaining:.2f}")
    correction = models.Payment(
        order_id=order.id,
        amount=amount,
        payment_method=original.payment_method,
        status="Completed",
        transaction_id=f"TXN-{entry_type}-{uuid.uuid4().hex[:10].upper()}",
        entry_type=entry_type,
        original_payment_id=original.id,
        actor_user_id=actor.id,
        actor_role=actor.role,
        reason=reason,
    )
    try:
        db.add(correction)
        db.flush()
        restore_order_recipe_stock(db, order, correction, original, actor)
        _update_order_settlement_state(db, order)
        _audit_financial(db, actor, action, correction, reason)
        db.commit()
        db.refresh(correction)
        return correction
    except Exception:
        db.rollback()
        raise


@router.post("/{payment_id}/refund", response_model=schemas.PaymentResponse)
def refund_payment(
    payment_id: int,
    request: schemas.PaymentRefund,
    db: Session = Depends(get_db),
    admin: models.User = Depends(get_current_manager),
):
    return _create_correction(payment_id, request, "REFUND", "payment.refunded", db, admin)


@router.post("/{payment_id}/reverse", response_model=schemas.PaymentResponse)
def reverse_payment(
    payment_id: int,
    request: schemas.PaymentReversal,
    db: Session = Depends(get_db),
    admin: models.User = Depends(get_current_manager),
):
    return _create_correction(payment_id, request, "REVERSAL", "payment.reversed", db, admin)


@router.delete("/{payment_id}", status_code=status.HTTP_403_FORBIDDEN)
def delete_payment(payment_id: int, _admin: models.User = Depends(get_current_super_admin)):
    raise HTTPException(status_code=403, detail="Payment history is append-only; record a refund or reversal instead")
