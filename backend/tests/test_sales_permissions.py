import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
import schemas
from auth import get_current_manager, get_password_hash, require_permission
from migrations import migrate_existing_schema
from routers import expenses, inventory, orders, payments, products, reports


class StaffSalesPermissionTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(bind=self.engine)
        migrate_existing_schema(self.engine)
        self.db = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)()
        patcher = patch.dict(os.environ, {"OTP_HASH_SECRET": "sales-tests-pepper-value-longer-than-32"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)

        self.staff = models.User(username="barista", email="barista@example.com", hashed_password=get_password_hash("StaffPass1234"), role="STAFF", email_verified=True, is_active=True)
        self.admin = models.User(username="manager", email="manager@example.com", hashed_password="unused", role="ADMIN", email_verified=True, is_active=True)
        self.super_admin = models.User(username="owner", email="owner@example.com", hashed_password="unused", role="SUPER_ADMIN", email_verified=True, is_active=True)
        self.db.add_all([self.staff, self.admin, self.super_admin])
        self.db.flush()
        permission = models.StaffPermission(key="manage_orders", label="Manage orders")
        self.db.add(permission)
        self.db.flush()
        self.db.add(models.UserPermission(user_id=self.staff.id, permission_id=permission.id, granted_by_user_id=self.super_admin.id))
        self.product = models.Product(name="Latte", price=4.0, is_available=True)
        self.db.add(self.product)
        self.db.commit()

    def order_request(self, discount_code=None):
        return schemas.OrderCreate(
            customer_name="Walk-in", payment_method="Cash", discount_code=discount_code,
            items=[schemas.OrderItemCreate(product_id=self.product.id, quantity=1, size="Medium", sugar="100%", beverage_type="iced")],
        )

    def unpaid_order(self):
        return orders.create_order(self.order_request(), self.db, self.staff)

    def mark_paid(self, order):
        order.payment_status = "Paid"
        payment = models.Payment(
            order_id=order.id, amount=order.total_amount, payment_method="Cash", status="Completed",
            transaction_id=f"TXN-SALES-{order.id}", entry_type="PAYMENT", actor_user_id=self.staff.id,
            actor_role="STAFF",
        )
        self.db.add(payment)
        self.db.commit()
        self.db.refresh(order)
        return payment

    def test_staff_cannot_apply_discount_and_admin_discounts_remain_business_rule_validated(self):
        with self.assertRaises(HTTPException) as denied:
            orders.create_order(self.order_request("WELCOME10"), self.db, self.staff)
        self.assertEqual(denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as invalid_promo:
            orders.create_order(self.order_request("MADEUP20"), self.db, self.admin)
        self.assertEqual(invalid_promo.exception.status_code, 400)
        discounted = orders.create_order(self.order_request("WELCOME10"), self.db, self.admin)
        self.assertEqual(discounted.discount_code, "WELCOME10")
        self.assertGreater(discounted.discount_amount, 0)

    def test_staff_cannot_change_product_base_price(self):
        request = schemas.ProductCreate(name="Latte", price=9.0, is_available=True)
        with self.assertRaises(HTTPException) as denied:
            products.update_product(self.product.id, request, self.db, self.staff)
        self.assertEqual(denied.exception.status_code, 403)
        self.db.refresh(self.product)
        self.assertEqual(self.product.price, 4.0)

    def test_admin_product_price_change_requires_reason_and_is_audited(self):
        with self.assertRaises(HTTPException) as missing_reason:
            products.update_product(self.product.id, schemas.ProductCreate(name="Latte", price=4.5), self.db, self.admin)
        self.assertEqual(missing_reason.exception.status_code, 400)
        updated = products.update_product(
            self.product.id,
            schemas.ProductCreate(name="Latte", price=4.5, reason="Supplier cost increased"),
            self.db,
            self.admin,
        )
        self.assertEqual(updated.price, 4.5)
        audit = self.db.query(models.AuditLog).filter_by(action="product.price_changed").one()
        self.assertEqual(audit.actor_user_id, self.admin.id)
        self.assertEqual(audit.actor_role, "ADMIN")
        self.assertEqual(audit.amount, 4.5)
        self.assertEqual(audit.reason, "Supplier cost increased")

    def test_staff_can_edit_items_and_cancel_only_an_unpaid_order(self):
        order = self.unpaid_order()
        edited = orders.update_unpaid_order_items(
            order.id,
            schemas.OrderItemsUpdate(items=[schemas.OrderItemCreate(product_id=self.product.id, quantity=2, size="Large", sugar="50%", beverage_type="hot")]),
            self.db,
            self.staff,
        )
        self.assertEqual(edited.items[0].quantity, 2)
        self.assertEqual(edited.total_amount, 10.75)
        self.assertEqual(self.db.query(models.Payment).filter_by(order_id=order.id, status="Pending").count(), 2)
        cancelled = orders.update_order_status(order.id, schemas.OrderUpdate(status="Cancelled"), self.db, self.staff)
        self.assertEqual(cancelled.status, "Cancelled")
        self.assertEqual(self.db.query(models.AuditLog).filter_by(action="order.cancelled", actor_user_id=self.staff.id).count(), 1)

    def test_staff_without_manage_orders_cannot_create_orders_directly(self):
        self.db.query(models.UserPermission).filter(models.UserPermission.user_id == self.staff.id).delete()
        self.db.commit()
        with self.assertRaises(HTTPException) as denied:
            orders.create_order(self.order_request(), self.db, self.staff)
        self.assertEqual(denied.exception.status_code, 403)

    def test_payment_collection_appends_a_completed_transaction_and_audit(self):
        order = self.unpaid_order()
        pending = self.db.query(models.Payment).filter_by(order_id=order.id, status="Pending").one()
        pending_snapshot = (pending.amount, pending.payment_method, pending.transaction_id, pending.status)
        completed = payments.collect_order_payment(schemas.PaymentCollect(order_id=order.id, payment_method="Cash"), self.db, self.staff)
        self.assertEqual((pending.amount, pending.payment_method, pending.transaction_id, pending.status), pending_snapshot)
        self.assertEqual(completed.entry_type, "PAYMENT")
        self.assertEqual(completed.status, "Completed")
        self.assertNotEqual(completed.transaction_id, pending.transaction_id)
        self.assertEqual(self.db.query(models.Payment).filter_by(order_id=order.id).count(), 2)
        audit = self.db.query(models.AuditLog).filter_by(action="payment.collected").one()
        self.assertEqual(audit.actor_user_id, self.staff.id)
        self.assertEqual(audit.actor_role, "STAFF")
        self.assertEqual(audit.order_id, order.id)
        self.assertEqual(audit.transaction_id, completed.transaction_id)
        self.assertEqual(audit.amount, order.total_amount)

    def test_pos_quote_applies_server_priced_variations_addons_tax_and_service(self):
        request = schemas.OrderQuoteRequest(items=[schemas.OrderItemCreate(
            product_id=self.product.id, quantity=1, size="Large", sugar="50%", beverage_type="iced", extras=["extra espresso"],
        )])
        with patch.dict(os.environ, {"POS_TAX_RATE_PERCENT": "10", "POS_SERVICE_CHARGE_RATE_PERCENT": "5"}):
            quote = orders.quote_pos_order(request, self.db, self.staff)
        self.assertEqual(quote.subtotal_amount, 5.5)
        self.assertEqual(quote.tax_amount, 0.55)
        self.assertEqual(quote.service_charge_amount, 0.28)
        self.assertEqual(quote.total_amount, 6.33)

    def test_pos_order_requires_authorized_cashier_and_persists_charge_breakdown(self):
        request = self.order_request()
        request.sales_channel = "pos"
        with patch.dict(os.environ, {"POS_TAX_RATE_PERCENT": "10", "POS_SERVICE_CHARGE_RATE_PERCENT": "5"}):
            order = orders.create_order(request, self.db, self.staff)
        self.assertEqual(order.sales_channel, "pos")
        self.assertEqual(order.subtotal_amount, 4.0)
        self.assertEqual(order.tax_amount, 0.4)
        self.assertEqual(order.service_charge_amount, 0.2)
        self.assertEqual(order.total_amount, 4.6)
        self.assertEqual(order.payment_status, "Unpaid")

    def test_inventory_movements_are_audited_and_idempotent(self):
        item = models.Inventory(item_name="Beans", category="Beans", quantity=10, unit="kg", min_threshold=2, cost_per_unit=12)
        self.db.add(item)
        self.db.commit()
        request = schemas.InventoryMovementCreate(movement_type="STOCK_IN", quantity=2, reason="Delivery received", idempotency_key="beans-delivery-001")
        first = inventory.create_inventory_movement(item.id, request, self.db, self.super_admin)
        second = inventory.create_inventory_movement(item.id, request, self.db, self.super_admin)
        self.db.refresh(item)
        self.assertEqual(item.quantity, 12)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(self.db.query(models.InventoryMovement).filter_by(inventory_id=item.id).count(), 1)
        self.assertEqual(self.db.query(models.AuditLog).filter_by(action="inventory.stock_in").count(), 1)

    def test_paid_order_consumes_recipe_once_and_refund_restores_stock(self):
        stock = models.Inventory(item_name="Beans", category="Beans", quantity=1, unit="kg", min_threshold=.1, cost_per_unit=20)
        self.db.add(stock)
        self.db.flush()
        self.db.add(models.RecipeIngredient(product_id=self.product.id, inventory_id=stock.id, quantity_required=.02))
        self.db.commit()
        order = self.unpaid_order()
        payment = payments.collect_order_payment(schemas.PaymentCollect(order_id=order.id, payment_method="Cash"), self.db, self.staff)
        self.db.refresh(stock)
        self.assertAlmostEqual(stock.quantity, .98)
        with self.assertRaises(HTTPException):
            payments.collect_order_payment(schemas.PaymentCollect(order_id=order.id, payment_method="Cash"), self.db, self.staff)
        self.db.refresh(stock)
        self.assertAlmostEqual(stock.quantity, .98)
        before_refund = reports.get_financials("all", self.db, self.super_admin)
        self.assertAlmostEqual(before_refund["cost_of_goods_sold"], .4)
        restored = payments.refund_payment(payment.id, schemas.PaymentRefund(reason="Customer returned order"), self.db, self.admin)
        self.db.refresh(stock)
        self.assertEqual(restored.entry_type, "REFUND")
        self.assertAlmostEqual(stock.quantity, 1.0)
        self.assertEqual(self.db.query(models.InventoryMovement).filter_by(order_id=order.id, movement_type="SALE_CONSUMPTION").count(), 1)
        self.assertEqual(self.db.query(models.InventoryMovement).filter_by(order_id=order.id, movement_type="REFUND_RETURN").count(), 1)
        after_refund = reports.get_financials("all", self.db, self.super_admin)
        self.assertEqual(after_refund["cost_of_goods_sold"], 0)

    def test_excel_export_is_a_valid_xlsx_download(self):
        response = reports.export_business_report("all", None, None, self.db, self.super_admin)
        self.assertEqual(response.media_type, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertTrue(response.body.startswith(b"PK"))

    def test_operating_expense_is_audited_and_included_in_profit(self):
        request = schemas.ExternalExpenseCreate(name="Ice delivery", category="Transport", amount=12.5, payment_method="Cash")
        expense = expenses.create_expense(request, self.db, self.admin)
        finance = reports.get_financials("all", self.db, self.super_admin)
        self.assertEqual(expense.amount, 12.5)
        self.assertEqual(finance["operating_expenses"], 12.5)
        self.assertEqual(finance["total_expenses"], 12.5)
        self.assertEqual(self.db.query(models.AuditLog).filter_by(action="expense.recorded").count(), 1)

    def test_insufficient_recipe_stock_rolls_back_payment_and_order_state(self):
        stock = models.Inventory(item_name="Milk", category="Dairy", quantity=.01, unit="liter", min_threshold=.1, cost_per_unit=3)
        self.db.add(stock)
        self.db.flush()
        self.db.add(models.RecipeIngredient(product_id=self.product.id, inventory_id=stock.id, quantity_required=.05))
        self.db.commit()
        order = self.unpaid_order()
        with self.assertRaises(HTTPException) as shortage:
            payments.collect_order_payment(schemas.PaymentCollect(order_id=order.id, payment_method="Cash"), self.db, self.staff)
        self.assertEqual(shortage.exception.status_code, 409)
        self.db.refresh(order)
        self.db.refresh(stock)
        self.assertEqual(order.payment_status, "Unpaid")
        self.assertEqual(stock.quantity, .01)

    def test_staff_cannot_delete_or_edit_paid_orders_or_completed_transactions(self):
        order = self.unpaid_order()
        payment = self.mark_paid(order)
        with self.assertRaises(HTTPException) as delete_order_denied:
            orders.delete_order(order.id, self.staff)
        self.assertEqual(delete_order_denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as edit_denied:
            orders.update_unpaid_order_items(
                order.id,
                schemas.OrderItemsUpdate(items=[schemas.OrderItemCreate(product_id=self.product.id, quantity=2)]),
                self.db,
                self.staff,
            )
        self.assertEqual(edit_denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as cancel_denied:
            orders.update_order_status(order.id, schemas.OrderUpdate(status="Cancelled"), self.db, self.staff)
        self.assertEqual(cancel_denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as payment_delete_denied:
            payments.delete_payment(payment.id, self.super_admin)
        self.assertEqual(payment_delete_denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as duplicate_collect:
            payments.collect_order_payment(schemas.PaymentCollect(order_id=order.id, payment_method="Cash"), self.db, self.staff)
        self.assertEqual(duplicate_collect.exception.status_code, 409)
        with self.assertRaises(HTTPException) as staff_cannot_refund:
            get_current_manager(current_user=self.staff)
        self.assertEqual(staff_cannot_refund.exception.status_code, 403)
        self.assertEqual(self.db.query(models.Payment).filter_by(id=payment.id).count(), 1)

    def test_admin_refund_requires_reason_and_keeps_the_completed_transaction(self):
        order = self.unpaid_order()
        payment = self.mark_paid(order)
        with self.assertRaises(HTTPException) as missing_reason:
            payments.refund_payment(payment.id, schemas.PaymentRefund(reason="   "), self.db, self.admin)
        self.assertEqual(missing_reason.exception.status_code, 400)
        refunded = payments.refund_payment(payment.id, schemas.PaymentRefund(reason="Customer returned the order"), self.db, self.admin)
        self.assertEqual(refunded.status, "Completed")
        self.assertEqual(refunded.entry_type, "REFUND")
        self.assertEqual(refunded.original_payment_id, payment.id)
        self.assertNotEqual(refunded.transaction_id, payment.transaction_id)
        self.db.refresh(payment)
        self.assertEqual(payment.status, "Completed")
        self.assertEqual(payment.amount, order.total_amount)
        self.db.refresh(order)
        self.assertEqual(order.payment_status, "Refunded")
        self.assertEqual(self.db.query(models.Payment).filter_by(id=payment.id).count(), 1)
        audit = self.db.query(models.AuditLog).filter_by(action="payment.refunded").one()
        self.assertIn("Customer returned the order", audit.details)
        cancelled = orders.update_order_status(order.id, schemas.OrderUpdate(status="Cancelled", reason="Refunded after customer return"), self.db, self.admin)
        self.assertEqual(cancelled.status, "Cancelled")
        self.assertEqual(self.db.query(models.AuditLog).filter_by(action="order.cancelled", actor_user_id=self.admin.id).count(), 1)

    def test_paid_order_items_and_totals_are_immutable_at_the_database_layer(self):
        order = self.unpaid_order()
        self.mark_paid(order)
        with self.assertRaises(HTTPException) as admin_correction_denied:
            orders.update_unpaid_order_items(
                order.id,
                schemas.OrderItemsUpdate(items=[schemas.OrderItemCreate(product_id=self.product.id, quantity=1)], reason="Not allowed to rewrite paid lines"),
                self.db,
                self.admin,
            )
        self.assertEqual(admin_correction_denied.exception.status_code, 409)
        with self.assertRaises(IntegrityError):
            self.db.query(models.Order).filter_by(id=order.id).update({models.Order.total_amount: 1.0})
            self.db.commit()
        self.db.rollback()
        with self.assertRaises(IntegrityError):
            self.db.query(models.OrderItem).filter_by(order_id=order.id).delete(synchronize_session=False)
            self.db.commit()
        self.db.rollback()
        payment = self.db.query(models.Payment).filter_by(order_id=order.id, status="Completed").one()
        with self.assertRaises(IntegrityError):
            self.db.query(models.Payment).filter_by(id=payment.id).update({models.Payment.amount: 0.01})
            self.db.commit()
        self.db.rollback()
        with self.assertRaises(IntegrityError):
            self.db.query(models.Payment).filter_by(id=payment.id).delete(synchronize_session=False)
            self.db.commit()
        self.db.rollback()
        with self.assertRaises(IntegrityError):
            self.db.query(models.Order).filter_by(id=order.id).delete(synchronize_session=False)
            self.db.commit()
        self.db.rollback()

    def test_refunds_and_reversals_are_new_transactions_and_reporting_does_not_double_count(self):
        order = self.unpaid_order()
        payment = self.mark_paid(order)
        refund = payments.refund_payment(payment.id, schemas.PaymentRefund(reason="Partial refund", amount=1.0), self.db, self.admin)
        reversal = payments.reverse_payment(payment.id, schemas.PaymentReversal(reason="Processor correction", amount=0.5), self.db, self.admin)
        self.assertEqual(payment.status, "Completed")
        self.assertEqual(payment.amount, 5.25)
        self.assertEqual((refund.entry_type, reversal.entry_type), ("REFUND", "REVERSAL"))
        self.assertEqual(self.db.query(models.Payment).filter_by(order_id=order.id).count(), 4)

        financials = reports.get_financials("all", self.db, self.super_admin)
        self.assertEqual(financials["gross_sales"], 5.25)
        self.assertEqual(financials["total_refunds"], 1.0)
        self.assertEqual(financials["total_reversals"], 0.5)
        self.assertEqual(financials["net_sales"], 3.75)
        audit = self.db.query(models.AuditLog).filter_by(action="payment.refunded").one()
        self.assertEqual(audit.actor_user_id, self.admin.id)
        self.assertEqual(audit.actor_role, "ADMIN")
        self.assertEqual(audit.order_id, order.id)
        self.assertEqual(audit.transaction_id, refund.transaction_id)
        self.assertEqual(audit.amount, 1.0)
        self.assertEqual(audit.reason, "Partial refund")
        with self.assertRaises(IntegrityError):
            self.db.query(models.AuditLog).filter_by(id=audit.id).update({models.AuditLog.reason: "rewritten"})
            self.db.commit()
        self.db.rollback()
        with self.assertRaises(IntegrityError):
            self.db.query(models.AuditLog).filter_by(id=audit.id).delete(synchronize_session=False)
            self.db.commit()
        self.db.rollback()

        with self.assertRaises(HTTPException) as too_large:
            payments.reverse_payment(payment.id, schemas.PaymentReversal(reason="Exceeds remaining", amount=4.0), self.db, self.admin)
        self.assertEqual(too_large.exception.status_code, 400)

    def test_super_admin_can_refund_and_action_is_audited(self):
        order = self.unpaid_order()
        payment = self.mark_paid(order)
        refunded = payments.refund_payment(payment.id, schemas.PaymentRefund(reason="Approved by system owner"), self.db, self.super_admin)
        self.assertEqual(refunded.entry_type, "REFUND")
        self.assertEqual(self.db.query(models.AuditLog).filter_by(action="payment.refunded", actor_user_id=self.super_admin.id).count(), 1)

    def test_legacy_refunded_payment_is_migrated_to_original_plus_refund_entry(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(bind=engine)
        session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
        try:
            legacy_order = models.Order(order_number="ORD-LEGACY-REFUND", customer_name="Legacy", total_amount=7.5, payment_status="Refunded")
            session.add(legacy_order)
            session.flush()
            original = models.Payment(order_id=legacy_order.id, amount=7.5, payment_method="Cash", status="Refunded", transaction_id="TXN-LEGACY-ORIGINAL")
            session.add(original)
            session.commit()

            migrate_existing_schema(engine)
            rows = session.query(models.Payment).filter_by(order_id=legacy_order.id).order_by(models.Payment.id).all()
            session.expire_all()
            original = session.query(models.Payment).filter_by(transaction_id="TXN-LEGACY-ORIGINAL").one()
            refund = session.query(models.Payment).filter_by(entry_type="REFUND", original_payment_id=original.id).one()
            self.assertEqual(original.status, "Completed")
            self.assertEqual(original.amount, 7.5)
            self.assertEqual(refund.status, "Completed")
            self.assertEqual(refund.amount, 7.5)
            self.assertEqual(len(rows), 2)
            audit = session.query(models.AuditLog).filter_by(action="payment.legacy_refund_imported").one()
            self.assertEqual(audit.actor_role, "SYSTEM")
            self.assertEqual(audit.order_id, legacy_order.id)
            self.assertEqual(audit.amount, 7.5)
        finally:
            session.close()
            engine.dispose()

    def test_admin_paid_order_cancellation_requires_audited_refund_first(self):
        order = self.unpaid_order()
        self.mark_paid(order)
        with self.assertRaises(HTTPException) as paid_cancel:
            orders.update_order_status(order.id, schemas.OrderUpdate(status="Cancelled", reason="Customer request"), self.db, self.admin)
        self.assertEqual(paid_cancel.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
