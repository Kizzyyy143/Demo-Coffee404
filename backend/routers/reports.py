from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict, Any, Literal

from database import get_db
import models
import schemas
from auth import require_permission

router = APIRouter(prefix="/reports", tags=["Reports"])

ReportPeriod = Literal["all", "day", "week", "month", "year"]
PERIOD_LENGTHS = {
    "day": timedelta(days=1),
    "week": timedelta(days=7),
    "month": timedelta(days=30),
    "year": timedelta(days=365),
}


def _period_start(period: ReportPeriod):
    duration = PERIOD_LENGTHS.get(period)
    return datetime.utcnow() - duration if duration else None


@router.get("/dashboard", response_model=schemas.DashboardReport)
def get_dashboard_metrics(period: ReportPeriod = "all", db: Session = Depends(get_db), _staff=Depends(require_permission("view_reports"))):
    period_start = _period_start(period)
    def payment_total(entry_type):
        query = db.query(func.coalesce(func.sum(models.Payment.amount), 0.0)).filter(
            models.Payment.status == "Completed",
            models.Payment.entry_type == entry_type,
        )
        if period_start:
            query = query.filter(models.Payment.created_at >= period_start)
        return float(query.scalar() or 0.0)

    total_sales = payment_total("PAYMENT") - payment_total("REFUND") - payment_total("REVERSAL")
    total_sales = float(Decimal(str(total_sales)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    revenue_query = db.query(models.Order).filter(models.Order.status != "Cancelled", models.Order.payment_status == "Paid")
    if period_start:
        revenue_query = revenue_query.filter(models.Order.created_at >= period_start)
    revenue_order_count = revenue_query.count()

    orders_query = db.query(models.Order)
    if period_start:
        orders_query = orders_query.filter(models.Order.created_at >= period_start)
    total_orders = orders_query.count()
    total_customers = db.query(models.Customer).count()
    total_products = db.query(models.Product).count()
    
    low_stock_count = db.query(models.Inventory).filter(
        models.Inventory.quantity <= models.Inventory.min_threshold
    ).count()

    recent_orders = orders_query.order_by(models.Order.created_at.desc()).limit(5).all()

    return {
        "total_sales": float(total_sales),
        "revenue_order_count": revenue_order_count,
        "total_orders": total_orders,
        "total_customers": total_customers,
        "total_products": total_products,
        "low_stock_count": low_stock_count,
        "recent_orders": recent_orders
    }

@router.get("/top-products")
def get_top_selling_products(
    limit: int = 5,
    period: ReportPeriod = "all",
    db: Session = Depends(get_db),
    _staff=Depends(require_permission("view_reports")),
):
    period_start = _period_start(period)
    product_sales_query = (
        db.query(
            models.OrderItem.product_name,
            func.sum(models.OrderItem.quantity).label("total_sold"),
            func.sum(models.OrderItem.subtotal).label("total_revenue")
        )
        .join(models.Order, models.Order.id == models.OrderItem.order_id)
        .filter(
            models.Order.status != "Cancelled",
            models.Order.payment_status == "Paid",
        )
    )
    if period_start:
        product_sales_query = product_sales_query.filter(models.Order.created_at >= period_start)

    results = (
        product_sales_query
        .group_by(models.OrderItem.product_name)
        .order_by(func.sum(models.OrderItem.quantity).desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "product_name": row[0],
            "total_sold": row[1],
            "total_revenue": float(row[2] or 0.0)
        }
        for row in results
    ]

@router.get("/sales-summary")
def get_sales_summary(period: ReportPeriod = "all", db: Session = Depends(get_db), _staff=Depends(require_permission("view_reports"))):
    period_start = _period_start(period)
    status_query = db.query(models.Order.status, func.count(models.Order.id))
    if period_start:
        status_query = status_query.filter(models.Order.created_at >= period_start)
    status_counts = status_query.group_by(models.Order.status).all()
    return {status: count for status, count in status_counts}


@router.get("/financials")
def get_financials(
    period: ReportPeriod = "all",
    db: Session = Depends(get_db),
    actor: models.User = Depends(require_permission("view_reports")),
):
    period_start = _period_start(period)
    payment_query = db.query(models.Payment)
    if period_start:
        payment_query = payment_query.filter(models.Payment.created_at >= period_start)
    payments = payment_query.order_by(models.Payment.created_at.desc()).limit(500).all()

    def entry_total(entry_type):
        query = db.query(func.coalesce(func.sum(models.Payment.amount), 0.0)).filter(
            models.Payment.status == "Completed",
            models.Payment.entry_type == entry_type,
        )
        if period_start:
            query = query.filter(models.Payment.created_at >= period_start)
        return float(query.scalar() or 0.0)

    gross_sales = entry_total("PAYMENT")
    total_refunds = entry_total("REFUND")
    total_reversals = entry_total("REVERSAL")

    audit_query = db.query(models.AuditLog).filter(models.AuditLog.action.in_({
        "payment.intent.created", "payment.collected", "payment.manually_recorded",
        "payment.refunded", "payment.reversed", "payment.legacy_refund_imported", "order.discount.applied",
        "order.items_updated", "order.cancelled",
    }))
    if period_start:
        audit_query = audit_query.filter(models.AuditLog.created_at >= period_start)
    if actor.role == "STAFF":
        audit_query = audit_query.filter(models.AuditLog.actor_user_id == actor.id)
    audit_rows = audit_query.order_by(models.AuditLog.created_at.desc()).limit(500).all()

    def money(value):
        return float(Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    return {
        "gross_sales": money(gross_sales),
        "total_refunds": money(total_refunds),
        "total_reversals": money(total_reversals),
        "net_sales": money(gross_sales - total_refunds - total_reversals),
        "transactions": [schemas.PaymentResponse.model_validate(payment, from_attributes=True) for payment in payments],
        "refund_history": [schemas.PaymentResponse.model_validate(payment, from_attributes=True) for payment in payments if payment.entry_type == "REFUND"],
        "reversal_history": [schemas.PaymentResponse.model_validate(payment, from_attributes=True) for payment in payments if payment.entry_type == "REVERSAL"],
        "audit_history": [{
            "id": row.id,
            "actor_user_id": row.actor_user_id,
            "actor_username": row.actor.username if row.actor_user_id and row.actor else None,
            "actor_role": row.actor_role,
            "action": row.action,
            "timestamp": row.created_at,
            "amount": row.amount,
            "order_id": row.order_id,
            "transaction_id": row.transaction_id,
            "reason": row.reason,
        } for row in audit_rows],
    }

