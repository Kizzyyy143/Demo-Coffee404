import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from database import get_db
import models
import schemas
from auth import get_current_user, get_current_admin

router = APIRouter(prefix="/payments", tags=["Payments"])

def get_payment_staff(current_user: models.User = Depends(get_current_user)):
    if current_user.role not in {"admin", "cashier", "employee"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Payment staff access required")
    return current_user

@router.get("/", response_model=List[schemas.PaymentResponse])
def get_payments(db: Session = Depends(get_db), staff: models.User = Depends(get_payment_staff)):
    return db.query(models.Payment).order_by(models.Payment.created_at.desc()).all()

@router.post("/collect", response_model=schemas.PaymentResponse, status_code=status.HTTP_201_CREATED)
def collect_order_payment(
    payment_in: schemas.PaymentCollect,
    db: Session = Depends(get_db),
    staff: models.User = Depends(get_payment_staff),
):
    allowed_methods = {"Cash", "Credit Card", "KHQR", "Mobile Banking", "Bank Transfer"}
    if payment_in.payment_method not in allowed_methods:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported payment method")

    order = db.query(models.Order).filter(models.Order.id == payment_in.order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status == "Cancelled" or order.payment_status == "Refunded":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cancelled or refunded orders cannot be collected")

    already_completed = db.query(models.Payment.id).filter(
        models.Payment.order_id == order.id,
        models.Payment.status == "Completed",
    ).first()
    if order.payment_status == "Paid" or already_completed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order has already been paid")

    # Compare-and-set the order status so repeated requests cannot create a second collection.
    claimed = db.query(models.Order).filter(
        models.Order.id == order.id,
        models.Order.payment_status != "Paid",
    ).update({models.Order.payment_status: "Paid"}, synchronize_session=False)
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order has already been paid")

    pending_payment = db.query(models.Payment).filter(
        models.Payment.order_id == order.id,
        models.Payment.status == "Pending",
    ).order_by(models.Payment.created_at.desc()).first()
    if pending_payment:
        pending_payment.amount = order.total_amount
        pending_payment.payment_method = payment_in.payment_method
        pending_payment.status = "Completed"
        pending_payment.transaction_id = pending_payment.transaction_id or f"TXN-{uuid.uuid4().hex[:10].upper()}"
        payment = pending_payment
    else:
        payment = models.Payment(
            order_id=order.id,
            amount=order.total_amount,
            payment_method=payment_in.payment_method,
            status="Completed",
            transaction_id=f"TXN-{uuid.uuid4().hex[:10].upper()}",
        )
        db.add(payment)

    db.commit()
    db.refresh(payment)
    return payment

@router.get("/{payment_id}", response_model=schemas.PaymentResponse)
def get_payment(payment_id: int, db: Session = Depends(get_db), staff: models.User = Depends(get_payment_staff)):
    payment = db.query(models.Payment).filter(models.Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found")
    return payment

@router.post("/", response_model=schemas.PaymentResponse, status_code=status.HTTP_201_CREATED)
def create_payment(payment_in: schemas.PaymentCreate, db: Session = Depends(get_db)):
    order = db.query(models.Order).filter(models.Order.id == payment_in.order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    
    transaction_id = payment_in.transaction_id or f"TXN-{uuid.uuid4().hex[:10].upper()}"
    new_payment = models.Payment(
        order_id=payment_in.order_id,
        amount=payment_in.amount,
        payment_method=payment_in.payment_method or "Cash",
        status=payment_in.status or "Completed",
        transaction_id=transaction_id
    )
    db.add(new_payment)

    # Mark the corresponding order as Paid if completed
    if new_payment.status == "Completed":
        order.payment_status = "Paid"

    db.commit()
    db.refresh(new_payment)
    return new_payment

@router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_payment(payment_id: int, db: Session = Depends(get_db), admin: models.User = Depends(get_current_admin)):
    payment = db.query(models.Payment).filter(models.Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found")
    db.delete(payment)
    db.commit()
    return None

