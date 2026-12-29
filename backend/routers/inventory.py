import json
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
import models
import schemas
from auth import require_permission

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def deduct_order_recipe_stock(db: Session, order: models.Order, actor: models.User, reason: str = "Paid order ingredient usage"):
    requirements = []
    totals = {}
    for order_item in order.items:
        recipes = db.query(models.RecipeIngredient).filter_by(product_id=order_item.product_id).all()
        for recipe in recipes:
            amount = round(float(recipe.quantity_required) * int(order_item.quantity), 6)
            totals[recipe.inventory_id] = totals.get(recipe.inventory_id, 0.0) + amount
            requirements.append((order_item, recipe, amount))
    if not requirements:
        return []
    stocks = {row.id: row for row in db.query(models.Inventory).filter(models.Inventory.id.in_(totals)).with_for_update().all()}
    for inventory_id, amount in totals.items():
        item = stocks[inventory_id]
        if float(item.quantity) + 0.000001 < amount:
            raise HTTPException(status_code=409, detail=f"Insufficient stock for {item.item_name}")
    rows = []
    for order_item, recipe, amount in requirements:
        item = stocks[recipe.inventory_id]
        key = f"order:{order.id}:item:{order_item.id}:inventory:{item.id}:sale"
        rows.append(_movement(db, item, actor, "SALE_CONSUMPTION", -amount, reason,
                              order_id=order.id, order_item_id=order_item.id, idempotency_key=key))
        _audit(db, actor, "inventory.sale_consumption", item,
               {"movement_id": rows[-1].id, "order_id": order.id, "order_item_id": order_item.id,
                "quantity": rows[-1].quantity, "quantity_after": rows[-1].quantity_after, "reason": reason})
    return rows


def restore_order_recipe_stock(db: Session, order: models.Order, correction: models.Payment, original: models.Payment, actor: models.User):
    if float(original.amount) <= 0:
        return []
    consumption = db.query(models.InventoryMovement).filter_by(order_id=order.id, movement_type="SALE_CONSUMPTION").all()
    rows = []
    ratio = min(1.0, max(0.0, float(correction.amount) / float(original.amount)))
    for consumed in consumption:
        amount = round(abs(float(consumed.quantity)) * ratio, 6)
        if amount <= 0:
            continue
        item = db.query(models.Inventory).filter_by(id=consumed.inventory_id).with_for_update().first()
        if not item:
            continue
        key = f"payment-correction:{correction.id}:inventory-movement:{consumed.id}"
        row = _movement(db, item, actor, "REFUND_RETURN", amount, correction.reason,
                        order_id=order.id, order_item_id=consumed.order_item_id,
                        idempotency_key=key, reversal_of_id=consumed.id, unit_cost=consumed.unit_cost)
        rows.append(row)
        _audit(db, actor, "inventory.refund_return", item,
               {"movement_id": row.id, "reversal_of_id": consumed.id, "order_id": order.id,
                "quantity": row.quantity, "quantity_after": row.quantity_after, "reason": correction.reason})
    return rows


def _audit(db: Session, actor: models.User, action: str, item: models.Inventory, details: dict):
    db.add(models.AuditLog(
        actor_user_id=actor.id, actor_role=actor.role, action=action,
        target_type="inventory", target_id=str(item.id), amount=details.get("quantity"),
        reason=details.get("reason"), details=json.dumps(details, ensure_ascii=False, sort_keys=True),
    ))


def _movement(db: Session, item: models.Inventory, actor: models.User | None, movement_type: str,
              delta: float, reason: str | None = None, order_id: int | None = None,
              order_item_id: int | None = None, idempotency_key: str | None = None,
              reversal_of_id: int | None = None, unit_cost: float | None = None):
    before = round(float(item.quantity), 6)
    after = round(before + delta, 6)
    if after < -0.000001:
        raise HTTPException(status_code=409, detail=f"Insufficient stock for {item.item_name}")
    if idempotency_key:
        existing = db.query(models.InventoryMovement).filter_by(idempotency_key=idempotency_key).first()
        if existing:
            return existing
    row = models.InventoryMovement(
        inventory_id=item.id, order_id=order_id, order_item_id=order_item_id,
        reversal_of_id=reversal_of_id, movement_type=movement_type,
        quantity=round(delta, 6), quantity_before=before, quantity_after=max(0.0, after),
        unit_cost=round(float(item.cost_per_unit if unit_cost is None else unit_cost), 6),
        idempotency_key=idempotency_key, actor_user_id=actor.id if actor else None,
        actor_role=actor.role if actor else "SYSTEM", reason=reason,
    )
    item.quantity = max(0.0, after)
    db.add(row)
    db.flush()
    return row


def _movement_view(row: models.InventoryMovement):
    return {
        "id": row.id, "inventory_id": row.inventory_id, "order_id": row.order_id,
        "order_item_id": row.order_item_id, "reversal_of_id": row.reversal_of_id,
        "movement_type": row.movement_type, "quantity": row.quantity,
        "quantity_before": row.quantity_before, "quantity_after": row.quantity_after,
        "unit_cost": row.unit_cost, "idempotency_key": row.idempotency_key,
        "actor_user_id": row.actor_user_id, "actor_role": row.actor_role,
        "reason": row.reason, "created_at": row.created_at,
        "inventory_name": row.inventory.item_name if row.inventory else None,
        "unit": row.inventory.unit if row.inventory else None,
    }


@router.get("/", response_model=List[schemas.InventoryResponse])
def get_inventory(db: Session = Depends(get_db), _staff=Depends(require_permission("manage_inventory"))):
    return db.query(models.Inventory).order_by(models.Inventory.item_name.asc()).all()


@router.get("/alerts", response_model=List[schemas.InventoryAlertResponse])
def get_inventory_alerts(db: Session = Depends(get_db), _staff=Depends(require_permission("manage_inventory"))):
    rows = db.query(models.Inventory).filter(models.Inventory.quantity <= models.Inventory.min_threshold).order_by(models.Inventory.quantity.asc()).all()
    return [{"id": item.id, "item_name": item.item_name, "quantity": item.quantity, "unit": item.unit,
             "min_threshold": item.min_threshold, "out_of_stock": item.quantity <= 0} for item in rows]


@router.get("/movements", response_model=List[schemas.InventoryMovementResponse])
def get_inventory_movements(limit: int = 200, db: Session = Depends(get_db), _staff=Depends(require_permission("manage_inventory"))):
    limit = max(1, min(int(limit), 500))
    rows = db.query(models.InventoryMovement).order_by(models.InventoryMovement.created_at.desc(), models.InventoryMovement.id.desc()).limit(limit).all()
    return [_movement_view(row) for row in rows]


@router.get("/recipes/{product_id}", response_model=List[schemas.RecipeIngredientResponse])
def get_product_recipe(product_id: int, db: Session = Depends(get_db), _staff=Depends(require_permission("manage_inventory"))):
    if not db.query(models.Product.id).filter(models.Product.id == product_id).first():
        raise HTTPException(status_code=404, detail="Product not found")
    rows = db.query(models.RecipeIngredient).filter_by(product_id=product_id).all()
    return [{"id": row.id, "product_id": row.product_id, "inventory_id": row.inventory_id,
             "inventory_name": row.inventory.item_name, "unit": row.inventory.unit,
             "quantity_required": row.quantity_required} for row in rows]


@router.put("/recipes/{product_id}", response_model=List[schemas.RecipeIngredientResponse])
def set_product_recipe(product_id: int, request: schemas.ProductRecipeUpdate, db: Session = Depends(get_db), actor: models.User = Depends(require_permission("manage_inventory"))):
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    ids = [ingredient.inventory_id for ingredient in request.ingredients]
    if len(ids) != len(set(ids)):
        raise HTTPException(status_code=400, detail="Each inventory item can appear only once in a recipe")
    inventory = {item.id: item for item in db.query(models.Inventory).filter(models.Inventory.id.in_(ids)).all()} if ids else {}
    if set(ids) != set(inventory):
        raise HTTPException(status_code=400, detail="One or more inventory items were not found")
    try:
        db.query(models.RecipeIngredient).filter_by(product_id=product_id).delete(synchronize_session=False)
        rows = [models.RecipeIngredient(product_id=product_id, inventory_id=ingredient.inventory_id,
                                        quantity_required=ingredient.quantity_required) for ingredient in request.ingredients]
        db.add_all(rows)
        db.add(models.AuditLog(actor_user_id=actor.id, actor_role=actor.role, action="inventory.recipe_updated",
                               target_type="product", target_id=str(product_id),
                               details=json.dumps({"ingredients": [ingredient.model_dump() for ingredient in request.ingredients]}, sort_keys=True)))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return [{"id": row.id, "product_id": product_id, "inventory_id": row.inventory_id,
             "inventory_name": inventory[row.inventory_id].item_name, "unit": inventory[row.inventory_id].unit,
             "quantity_required": row.quantity_required} for row in rows]


@router.get("/{item_id}", response_model=schemas.InventoryResponse)
def get_inventory_item(item_id: int, db: Session = Depends(get_db), _staff=Depends(require_permission("manage_inventory"))):
    item = db.query(models.Inventory).filter(models.Inventory.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found")
    return item


@router.post("/", response_model=schemas.InventoryResponse, status_code=status.HTTP_201_CREATED)
def create_inventory_item(item_in: schemas.InventoryCreate, db: Session = Depends(get_db), actor: models.User = Depends(require_permission("manage_inventory"))):
    item = models.Inventory(**item_in.model_dump())
    try:
        db.add(item)
        db.flush()
        if item.quantity > 0:
            _movement(db, item, actor, "STOCK_IN", item.quantity, "Opening stock")
        _audit(db, actor, "inventory.created", item, {"quantity": item.quantity, "reason": "Opening stock"})
        db.commit()
        db.refresh(item)
        return item
    except Exception:
        db.rollback()
        raise


@router.post("/{item_id}/movements", response_model=schemas.InventoryMovementResponse, status_code=status.HTTP_201_CREATED)
def create_inventory_movement(item_id: int, request: schemas.InventoryMovementCreate, db: Session = Depends(get_db), actor: models.User = Depends(require_permission("manage_inventory"))):
    item = db.query(models.Inventory).filter(models.Inventory.id == item_id).with_for_update().first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    if request.idempotency_key:
        existing = db.query(models.InventoryMovement).filter_by(idempotency_key=request.idempotency_key).first()
        if existing:
            return _movement_view(existing)
    delta = request.quantity if request.movement_type == "STOCK_IN" else -request.quantity if request.movement_type == "STOCK_OUT" else request.quantity - float(item.quantity)
    reason = (request.reason or "").strip() or None
    try:
        row = _movement(db, item, actor, request.movement_type, delta, reason, idempotency_key=request.idempotency_key)
        _audit(db, actor, f"inventory.{request.movement_type.lower()}", item,
               {"movement_id": row.id, "quantity": row.quantity, "quantity_after": row.quantity_after, "reason": reason})
        db.commit()
        db.refresh(row)
        return _movement_view(row)
    except IntegrityError:
        db.rollback()
        existing = db.query(models.InventoryMovement).filter_by(idempotency_key=request.idempotency_key).first() if request.idempotency_key else None
        if existing:
            return _movement_view(existing)
        raise
    except Exception:
        db.rollback()
        raise


@router.put("/{item_id}", response_model=schemas.InventoryResponse)
def update_inventory_item(item_id: int, item_in: schemas.InventoryCreate, db: Session = Depends(get_db), actor: models.User = Depends(require_permission("manage_inventory"))):
    item = db.query(models.Inventory).filter(models.Inventory.id == item_id).with_for_update().first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found")
    data = item_in.model_dump()
    new_quantity = data.pop("quantity")
    try:
        for key, value in data.items():
            setattr(item, key, value)
        delta = round(float(new_quantity) - float(item.quantity), 6)
        if delta:
            _movement(db, item, actor, "ADJUSTMENT", delta, "Stock count adjustment")
        _audit(db, actor, "inventory.updated", item, {"quantity_delta": delta, "quantity": item.quantity})
        db.commit()
        db.refresh(item)
        return item
    except Exception:
        db.rollback()
        raise


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inventory_item(item_id: int, db: Session = Depends(get_db), actor: models.User = Depends(require_permission("manage_inventory"))):
    item = db.query(models.Inventory).filter(models.Inventory.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found")
    if db.query(models.InventoryMovement.id).filter_by(inventory_id=item.id).first() or db.query(models.RecipeIngredient.id).filter_by(inventory_id=item.id).first():
        raise HTTPException(status_code=409, detail="Inventory with movement or recipe history cannot be deleted")
    _audit(db, actor, "inventory.deleted", item, {"quantity": item.quantity})
    db.delete(item)
    db.commit()
    return None
