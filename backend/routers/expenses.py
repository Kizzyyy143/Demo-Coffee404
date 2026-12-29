import json
from datetime import date, datetime, time, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
import models
import schemas
from auth import get_current_manager

router = APIRouter(prefix="/expenses", tags=["External expenses"])


@router.get("/", response_model=list[schemas.ExternalExpenseResponse])
def get_expenses(start_date: date | None = None, end_date: date | None = None,
                 db: Session = Depends(get_db), _actor: models.User = Depends(get_current_manager)):
    if bool(start_date) != bool(end_date) or (start_date and end_date and start_date > end_date):
        raise HTTPException(status_code=400, detail="Provide a valid start and end date")
    query = db.query(models.ExternalExpense)
    if start_date and end_date:
        query = query.filter(models.ExternalExpense.created_at >= datetime.combine(start_date, time.min),
                             models.ExternalExpense.created_at < datetime.combine(end_date + timedelta(days=1), time.min))
    return query.order_by(models.ExternalExpense.created_at.desc()).limit(1000).all()


@router.post("/", response_model=schemas.ExternalExpenseResponse, status_code=201)
def create_expense(request: schemas.ExternalExpenseCreate, db: Session = Depends(get_db), actor: models.User = Depends(get_current_manager)):
    expense = models.ExternalExpense(**request.model_dump(), actor_user_id=actor.id, actor_role=actor.role)
    try:
        db.add(expense)
        db.flush()
        db.add(models.AuditLog(
            actor_user_id=actor.id, actor_role=actor.role, action="expense.recorded",
            target_type="expense", target_id=str(expense.id), amount=expense.amount,
            details=json.dumps({"expense_id": expense.id, "name": expense.name, "category": expense.category,
                                "amount": expense.amount, "payment_method": expense.payment_method,
                                "reason": expense.notes}, ensure_ascii=False, sort_keys=True),
        ))
        db.commit()
        db.refresh(expense)
        return expense
    except Exception:
        db.rollback()
        raise
