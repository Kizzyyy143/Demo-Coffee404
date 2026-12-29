from datetime import datetime, timedelta, date, time
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape
from fastapi import APIRouter, Depends, Query, HTTPException, Response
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


def _date_bounds(period: ReportPeriod, start_date: date | None, end_date: date | None):
    if start_date or end_date:
        if not start_date or not end_date or start_date > end_date:
            raise HTTPException(status_code=400, detail="Provide a valid start and end date")
        return datetime.combine(start_date, time.min), datetime.combine(end_date + timedelta(days=1), time.min)
    now = datetime.utcnow()
    if period == "day":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif period == "year":
        start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        return None, None
    return start, None


def _in_bounds(query, column, bounds):
    start, end = bounds
    if start:
        query = query.filter(column >= start)
    if end:
        query = query.filter(column < end)
    return query


def _cost_of_goods_sold(db: Session, bounds):
    rows = _in_bounds(db.query(models.InventoryMovement.quantity, models.InventoryMovement.unit_cost)
                      .filter(models.InventoryMovement.movement_type.in_({"SALE_CONSUMPTION", "REFUND_RETURN"})),
                      models.InventoryMovement.created_at, bounds).all()
    return round(sum(-float(quantity) * float(unit_cost) for quantity, unit_cost in rows), 2)


def _money(value):
    return float(Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _xlsx(rows):
    def col_name(index):
        result = ""
        while index:
            index, remainder = divmod(index - 1, 26)
            result = chr(65 + remainder) + result
        return result
    xml_rows = []
    for row_num, values in enumerate(rows, 1):
        cells = []
        for col_num, value in enumerate(values, 1):
            reference = f"{col_name(col_num)}{row_num}"
            if isinstance(value, (int, float)):
                cells.append(f'<c r="{reference}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{reference}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>')
        xml_rows.append(f'<row r="{row_num}">{"".join(cells)}</row>')
    sheet = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{"".join(xml_rows)}</sheetData></worksheet>'
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        archive.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        archive.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="CoffeeWeb Report" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return stream.getvalue()


@router.get("/dashboard", response_model=schemas.DashboardReport)
def get_dashboard_metrics(period: ReportPeriod = "all", db: Session = Depends(get_db), _staff=Depends(require_permission("view_reports")), start_date: date | None = None, end_date: date | None = None):
    bounds = _date_bounds(period, start_date, end_date)
    def payment_total(entry_type):
        query = db.query(func.coalesce(func.sum(models.Payment.amount), 0.0)).filter(
            models.Payment.status == "Completed",
            models.Payment.entry_type == entry_type,
        )
        query = _in_bounds(query, models.Payment.created_at, bounds)
        return float(query.scalar() or 0.0)

    total_sales = payment_total("PAYMENT") - payment_total("REFUND") - payment_total("REVERSAL")
    total_sales = float(Decimal(str(total_sales)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    cogs = _cost_of_goods_sold(db, bounds)
    operating_expenses = _in_bounds(db.query(func.coalesce(func.sum(models.ExternalExpense.amount), 0.0)), models.ExternalExpense.created_at, bounds).scalar() or 0.0
    total_expenses = _money(cogs + float(operating_expenses))
    revenue_query = db.query(models.Order).filter(models.Order.status != "Cancelled", models.Order.payment_status == "Paid")
    revenue_query = _in_bounds(revenue_query, models.Order.created_at, bounds)
    revenue_order_count = revenue_query.count()

    orders_query = db.query(models.Order)
    orders_query = _in_bounds(orders_query, models.Order.created_at, bounds)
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
        "cost_of_goods_sold": cogs,
        "total_expenses": total_expenses,
        "operating_expenses": _money(operating_expenses),
        "estimated_profit": _money(total_sales - total_expenses),
        "recent_orders": recent_orders
    }

@router.get("/top-products")
def get_top_selling_products(
    limit: int = Query(default=5, ge=1, le=100),
    period: ReportPeriod = "all",
    db: Session = Depends(get_db),
    _staff=Depends(require_permission("view_reports")),
    start_date: date | None = None,
    end_date: date | None = None,
):
    bounds = _date_bounds(period, start_date, end_date)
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
    product_sales_query = _in_bounds(product_sales_query, models.Order.created_at, bounds)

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


@router.get("/product-performance")
def get_product_performance(
    period: ReportPeriod = "all", start_date: date | None = None, end_date: date | None = None,
    db: Session = Depends(get_db), _staff=Depends(require_permission("view_reports")),
):
    bounds = _date_bounds(period, start_date, end_date)
    sold = db.query(
        models.OrderItem.product_id.label("product_id"),
        func.sum(models.OrderItem.quantity).label("units_sold"),
        func.sum(models.OrderItem.subtotal).label("gross_revenue"),
    ).join(models.Order, models.Order.id == models.OrderItem.order_id).filter(
        models.Order.payment_status == "Paid", models.Order.status != "Cancelled",
    )
    sold = _in_bounds(sold, models.Order.created_at, bounds).group_by(models.OrderItem.product_id).subquery()
    product_rows = db.query(models.Product, func.coalesce(sold.c.units_sold, 0), func.coalesce(sold.c.gross_revenue, 0.0)).outerjoin(
        sold, sold.c.product_id == models.Product.id,
    ).all()
    products = [{"product_id": product.id, "product_name": product.name, "category": product.category.name if product.category else "Uncategorized",
                 "units_sold": int(units or 0), "gross_revenue": _money(revenue)} for product, units, revenue in product_rows]
    by_category = {}
    for product in products:
        row = by_category.setdefault(product["category"], {"category": product["category"], "units_sold": 0, "gross_revenue": 0.0})
        row["units_sold"] += product["units_sold"]
        row["gross_revenue"] = _money(row["gross_revenue"] + product["gross_revenue"])
    return {
        "best_selling_products": sorted(products, key=lambda row: (-row["units_sold"], row["product_name"]))[:10],
        "least_selling_products": sorted(products, key=lambda row: (row["units_sold"], row["product_name"]))[:10],
        "category_performance": sorted(by_category.values(), key=lambda row: (-row["gross_revenue"], row["category"])),
    }

@router.get("/sales-summary")
def get_sales_summary(period: ReportPeriod = "all", db: Session = Depends(get_db), _staff=Depends(require_permission("view_reports")), start_date: date | None = None, end_date: date | None = None):
    bounds = _date_bounds(period, start_date, end_date)
    status_query = db.query(models.Order.status, func.count(models.Order.id))
    status_query = _in_bounds(status_query, models.Order.created_at, bounds)
    status_counts = status_query.group_by(models.Order.status).all()
    return {status: count for status, count in status_counts}


@router.get("/financials")
def get_financials(
    period: ReportPeriod = "all",
    db: Session = Depends(get_db),
    actor: models.User = Depends(require_permission("view_reports")),
    start_date: date | None = None,
    end_date: date | None = None,
):
    bounds = _date_bounds(period, start_date, end_date)
    payment_query = db.query(models.Payment)
    payment_query = _in_bounds(payment_query, models.Payment.created_at, bounds)
    payments = payment_query.order_by(models.Payment.created_at.desc()).limit(500).all()

    def entry_total(entry_type):
        query = db.query(func.coalesce(func.sum(models.Payment.amount), 0.0)).filter(
            models.Payment.status == "Completed",
            models.Payment.entry_type == entry_type,
        )
        query = _in_bounds(query, models.Payment.created_at, bounds)
        return float(query.scalar() or 0.0)

    gross_sales = entry_total("PAYMENT")
    total_refunds = entry_total("REFUND")
    total_reversals = entry_total("REVERSAL")

    audit_query = db.query(models.AuditLog).filter(models.AuditLog.action.in_({
        "payment.intent.created", "payment.collected", "payment.manually_recorded",
        "payment.refunded", "payment.reversed", "payment.legacy_refund_imported", "order.discount.applied",
        "order.items_updated", "order.cancelled",
    }))
    audit_query = _in_bounds(audit_query, models.AuditLog.created_at, bounds)
    if actor.role == "STAFF":
        audit_query = audit_query.filter(models.AuditLog.actor_user_id == actor.id)
    audit_rows = audit_query.order_by(models.AuditLog.created_at.desc()).limit(500).all()

    cogs = _cost_of_goods_sold(db, bounds)
    operating_expenses = float(_in_bounds(db.query(func.coalesce(func.sum(models.ExternalExpense.amount), 0.0)), models.ExternalExpense.created_at, bounds).scalar() or 0.0)
    discount_query = db.query(func.coalesce(func.sum(models.Order.discount_amount), 0.0)).filter(
        models.Order.payment_status.in_({"Paid", "Refunded"}), models.Order.status != "Cancelled",
    )
    discount_total = float(_in_bounds(discount_query, models.Order.created_at, bounds).scalar() or 0.0)

    return {
        "gross_sales": _money(gross_sales),
        "total_refunds": _money(total_refunds),
        "total_reversals": _money(total_reversals),
        "net_sales": _money(gross_sales - total_refunds - total_reversals),
        "discount_total": _money(discount_total),
        "cost_of_goods_sold": _money(cogs),
        "operating_expenses": _money(operating_expenses),
        "total_expenses": _money(cogs + operating_expenses),
        "estimated_profit": _money(gross_sales - total_refunds - total_reversals - cogs - operating_expenses),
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


@router.get("/export.xlsx")
def export_business_report(
    period: ReportPeriod = "all", start_date: date | None = None, end_date: date | None = None,
    db: Session = Depends(get_db), actor: models.User = Depends(require_permission("view_reports")),
):
    finance = get_financials(period, db, actor, start_date, end_date)
    performance = get_product_performance(period, start_date, end_date, db, actor)
    rows = [
        ["CoffeeWeb-404 Business Report", ""],
        ["Gross sales", finance["gross_sales"]], ["Refunds", finance["total_refunds"]],
        ["Reversals", finance["total_reversals"]], ["Net sales", finance["net_sales"]],
        ["Discounts", finance["discount_total"]], ["Cost of goods sold", finance["cost_of_goods_sold"]],
        ["Operating expenses", finance["operating_expenses"]], ["Total expenses", finance["total_expenses"]],
        ["Estimated profit", finance["estimated_profit"]], [],
        ["Product", "Category", "Units sold", "Gross revenue"],
    ]
    rows.extend([[product["product_name"], product["category"], product["units_sold"], product["gross_revenue"]]
                 for product in performance["best_selling_products"]])
    rows.extend([[], ["Category", "Units sold", "Gross revenue"]])
    rows.extend([[category["category"], category["units_sold"], category["gross_revenue"]]
                 for category in performance["category_performance"]])
    return Response(
        content=_xlsx(rows),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=coffeeweb-business-report.xlsx"},
    )

