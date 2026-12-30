import json
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import inspect
from sqlalchemy.engine import Engine


def migrate_existing_schema(engine: Engine) -> None:
    inspector = inspect(engine)
    if inspector.has_table("users"):
        existing_columns = {column["name"] for column in inspector.get_columns("users")}
        with engine.begin() as connection:
            additions = (
                ("google_sub", "VARCHAR(255)"),
                ("apple_sub", "VARCHAR(255)"),
                ("profile_picture_url", "VARCHAR(500)"),
                ("email_verified", "BOOLEAN NOT NULL DEFAULT 1"),
                ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
                ("is_demo_account", "BOOLEAN NOT NULL DEFAULT 0"),
                ("must_change_password", "BOOLEAN NOT NULL DEFAULT 0"),
                ("email_verification_code_hash", "VARCHAR(64)"),
                ("email_verification_expires_at", "DATETIME"),
                ("email_verification_last_sent_at", "DATETIME"),
                ("email_verification_attempts", "INTEGER NOT NULL DEFAULT 0"),
                ("password_reset_code_hash", "VARCHAR(64)"),
                ("password_reset_expires_at", "DATETIME"),
                ("password_reset_last_sent_at", "DATETIME"),
                ("password_reset_attempts", "INTEGER NOT NULL DEFAULT 0"),
                ("invite_token_hash", "VARCHAR(64)"),
                ("invite_expires_at", "DATETIME"),
            )
            for column_name, column_type in additions:
                if column_name not in existing_columns:
                    connection.exec_driver_sql(f"ALTER TABLE users ADD COLUMN {column_name} {column_type}")
            connection.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub ON users (google_sub)")
            connection.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_apple_sub ON users (apple_sub)")
            connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_users_is_demo_account ON users (is_demo_account)")
            connection.exec_driver_sql("CREATE TABLE IF NOT EXISTS coffeeweb_schema_migrations (name VARCHAR(100) PRIMARY KEY, applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            role_migration = connection.exec_driver_sql(
                "SELECT name FROM coffeeweb_schema_migrations WHERE name = 'legacy_roles_v1'"
            ).first()
            if not role_migration:
                connection.exec_driver_sql("UPDATE users SET role = 'CUSTOMER' WHERE lower(role) = 'customer'")
                connection.exec_driver_sql("UPDATE users SET role = 'STAFF' WHERE lower(role) IN ('admin', 'employee', 'cashier', 'staff')")
                connection.exec_driver_sql("UPDATE users SET role = 'SUPER_ADMIN' WHERE upper(role) = 'SUPER_ADMIN'")
                connection.exec_driver_sql("UPDATE users SET role = 'CUSTOMER' WHERE upper(role) NOT IN ('CUSTOMER', 'STAFF', 'ADMIN', 'SUPER_ADMIN')")
                connection.exec_driver_sql("INSERT INTO coffeeweb_schema_migrations (name) VALUES ('legacy_roles_v1')")

    inspector = inspect(engine)
    if inspector.has_table("customers"):
        customer_columns = {column["name"] for column in inspector.get_columns("customers")}
        if "user_id" not in customer_columns:
            with engine.begin() as connection:
                connection.exec_driver_sql("ALTER TABLE customers ADD COLUMN user_id INTEGER REFERENCES users(id)")
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_customers_user_id ON customers (user_id)")

    inspector = inspect(engine)
    if inspector.has_table("orders"):
        order_columns = {column["name"] for column in inspector.get_columns("orders")}
        with engine.begin() as connection:
            if "user_id" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN user_id INTEGER REFERENCES users(id)")
            if "discount_code" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN discount_code VARCHAR(40)")
            if "discount_amount" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN discount_amount FLOAT NOT NULL DEFAULT 0")
            if "financial_revision" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN financial_revision INTEGER NOT NULL DEFAULT 0")
            if "subtotal_amount" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN subtotal_amount FLOAT NOT NULL DEFAULT 0")
            if "tax_amount" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN tax_amount FLOAT NOT NULL DEFAULT 0")
            if "service_charge_amount" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN service_charge_amount FLOAT NOT NULL DEFAULT 0")
            if "delivery_fee" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN delivery_fee FLOAT NOT NULL DEFAULT 0")
            if "sales_channel" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN sales_channel VARCHAR(20) NOT NULL DEFAULT 'storefront'")
            if "kitchen_notes" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN kitchen_notes TEXT")
            if "is_priority" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN is_priority BOOLEAN NOT NULL DEFAULT 0")
            if "business_date" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN business_date DATE")
            if "queue_number" not in order_columns:
                connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN queue_number INTEGER")
            connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_orders_user_id ON orders (user_id)")
            migrated_order_columns = {column["name"] for column in inspect(connection).get_columns("orders")}
            if {"payment_status", "status", "is_priority", "created_at"}.issubset(migrated_order_columns):
                connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_orders_kitchen_queue ON orders (payment_status, status, is_priority, created_at)")

            connection.exec_driver_sql("CREATE TABLE IF NOT EXISTS daily_queue_counters (business_date DATE PRIMARY KEY, last_queue_number INTEGER NOT NULL)")
            has_created_at = "created_at" in migrated_order_columns
            select_columns = "id, business_date, queue_number" + (", created_at" if has_created_at else "")
            rows = connection.exec_driver_sql(f"SELECT {select_columns} FROM orders ORDER BY id").mappings().all()
            try:
                phnom_penh = ZoneInfo("Asia/Phnom_Penh")
            except ZoneInfoNotFoundError:
                phnom_penh = timezone(timedelta(hours=7), name="Asia/Phnom_Penh")
            queue_maxima = {}
            prepared = []
            for row in rows:
                raw_business_date = row["business_date"]
                current_date = date.fromisoformat(str(raw_business_date)[:10]) if raw_business_date else None
                raw_created_at = row.get("created_at") if has_created_at else None
                if current_date is None and raw_created_at:
                    try:
                        created_at = datetime.fromisoformat(str(raw_created_at).replace("Z", "+00:00"))
                        if created_at.tzinfo is None:
                            created_at = created_at.replace(tzinfo=timezone.utc)
                        current_date = created_at.astimezone(phnom_penh).date()
                    except (TypeError, ValueError):
                        current_date = None
                if current_date is None:
                    current_date = datetime.now(phnom_penh).date()
                queue_number = row["queue_number"]
                if queue_number is not None:
                    queue_maxima[current_date] = max(queue_maxima.get(current_date, 0), int(queue_number))
                prepared.append((int(row["id"]), current_date, queue_number, raw_business_date is None))

            for order_id, current_date, queue_number, needs_business_date in prepared:
                if queue_number is None:
                    queue_maxima[current_date] = queue_maxima.get(current_date, 0) + 1
                    queue_number = queue_maxima[current_date]
                    connection.exec_driver_sql(
                        "UPDATE orders SET business_date = ?, queue_number = ? WHERE id = ?",
                        (current_date.isoformat(), queue_number, order_id),
                    )
                elif needs_business_date:
                    connection.exec_driver_sql("UPDATE orders SET business_date = ? WHERE id = ?", (current_date.isoformat(), order_id))

            for current_date, last_queue_number in queue_maxima.items():
                connection.exec_driver_sql(
                    "INSERT INTO daily_queue_counters (business_date, last_queue_number) VALUES (?, ?) "
                    "ON CONFLICT(business_date) DO UPDATE SET last_queue_number = MAX(last_queue_number, excluded.last_queue_number)",
                    (current_date.isoformat(), last_queue_number),
                )
            connection.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS uq_orders_business_date_queue_number ON orders (business_date, queue_number)")

    inspector = inspect(engine)
    if inspector.has_table("payments"):
        payment_columns = {column["name"] for column in inspector.get_columns("payments")}
        with engine.begin() as connection:
            payment_additions = (
                ("entry_type", "VARCHAR(20) NOT NULL DEFAULT 'PAYMENT'"),
                ("original_payment_id", "INTEGER REFERENCES payments(id)"),
                ("actor_user_id", "INTEGER REFERENCES users(id)"),
                ("actor_role", "VARCHAR(20)"),
                ("reason", "TEXT"),
            )
            for column_name, column_type in payment_additions:
                if column_name not in payment_columns:
                    connection.exec_driver_sql(f"ALTER TABLE payments ADD COLUMN {column_name} {column_type}")
            connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_payments_original_payment_id ON payments (original_payment_id)")
            connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_payments_actor_user_id ON payments (actor_user_id)")

    inspector = inspect(engine)
    if inspector.has_table("audit_logs"):
        audit_columns = {column["name"] for column in inspector.get_columns("audit_logs")}
        with engine.begin() as connection:
            audit_additions = (
                ("actor_role", "VARCHAR(20)"),
                ("order_id", "INTEGER REFERENCES orders(id)"),
                ("transaction_id", "VARCHAR(100)"),
                ("amount", "FLOAT"),
                ("reason", "TEXT"),
            )
            for column_name, column_type in audit_additions:
                if column_name not in audit_columns:
                    connection.exec_driver_sql(f"ALTER TABLE audit_logs ADD COLUMN {column_name} {column_type}")
            connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_audit_logs_order_id ON audit_logs (order_id)")
            connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_audit_logs_transaction_id ON audit_logs (transaction_id)")

    if inspect(engine).has_table("payments") and inspect(engine).has_table("coffeeweb_schema_migrations") and inspect(engine).has_table("audit_logs"):
        with engine.begin() as connection:
            migrated = connection.exec_driver_sql(
                "SELECT name FROM coffeeweb_schema_migrations WHERE name = 'financial_ledger_v1'"
            ).first()
            if not migrated:
                legacy_refunds = connection.exec_driver_sql(
                    "SELECT id, order_id, amount, payment_method, transaction_id FROM payments WHERE status = 'Refunded' AND entry_type = 'PAYMENT'"
                ).mappings().all()
                for original in legacy_refunds:
                    legacy_transaction_id = f"LEGACY-REFUND-{original['id']}"
                    reason = "Imported legacy refund; the original reason was not recorded."
                    connection.exec_driver_sql(
                        "UPDATE payments SET status = 'Completed' WHERE id = ?",
                        (original["id"],),
                    )
                    connection.exec_driver_sql(
                        "INSERT INTO payments (order_id, amount, payment_method, status, transaction_id, entry_type, original_payment_id, actor_role, reason, created_at) VALUES (?, ?, ?, 'Completed', ?, 'REFUND', ?, 'SYSTEM', ?, CURRENT_TIMESTAMP) ",
                        (original["order_id"], original["amount"], original["payment_method"], legacy_transaction_id, original["id"], reason),
                    )
                    connection.exec_driver_sql(
                        "INSERT INTO audit_logs (actor_user_id, actor_role, action, target_type, target_id, order_id, transaction_id, amount, reason, details, created_at) VALUES (NULL, 'SYSTEM', 'payment.legacy_refund_imported', 'payment', ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP) ",
                        (str(original["id"]), original["order_id"], legacy_transaction_id, original["amount"], reason,
                         json.dumps({"original_payment_id": original["id"], "order_id": original["order_id"], "transaction_id": legacy_transaction_id, "amount": original["amount"], "reason": reason}, sort_keys=True)),
                    )
                connection.exec_driver_sql("INSERT INTO coffeeweb_schema_migrations (name) VALUES ('financial_ledger_v1')")

    if engine.dialect.name == "sqlite":
        inspector = inspect(engine)
        with engine.begin() as connection:
            if inspector.has_table("inventory_movements"):
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS inventory_movements_immutable_update BEFORE UPDATE ON inventory_movements BEGIN SELECT RAISE(ABORT, 'inventory movements are immutable'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS inventory_movements_immutable_delete BEFORE DELETE ON inventory_movements BEGIN SELECT RAISE(ABORT, 'inventory movements are immutable'); END")
            if inspector.has_table("external_expenses"):
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS external_expenses_immutable_update BEFORE UPDATE ON external_expenses BEGIN SELECT RAISE(ABORT, 'expense records are immutable'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS external_expenses_immutable_delete BEFORE DELETE ON external_expenses BEGIN SELECT RAISE(ABORT, 'expense records are immutable'); END")
            if inspector.has_table("payments"):
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS payments_immutable_update BEFORE UPDATE ON payments BEGIN SELECT RAISE(ABORT, 'payment records are immutable'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS payments_immutable_delete BEFORE DELETE ON payments BEGIN SELECT RAISE(ABORT, 'payment records are immutable'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS payments_validate_insert BEFORE INSERT ON payments WHEN NEW.amount <= 0 OR NEW.entry_type NOT IN ('PAYMENT', 'REFUND', 'REVERSAL') BEGIN SELECT RAISE(ABORT, 'invalid financial transaction'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS payments_unique_transaction_id BEFORE INSERT ON payments WHEN NEW.transaction_id IS NOT NULL AND EXISTS (SELECT 1 FROM payments WHERE transaction_id = NEW.transaction_id) BEGIN SELECT RAISE(ABORT, 'transaction id must be unique'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS payments_correction_link_valid BEFORE INSERT ON payments WHEN NEW.entry_type IN ('REFUND', 'REVERSAL') AND NOT EXISTS (SELECT 1 FROM payments original WHERE original.id = NEW.original_payment_id AND original.order_id = NEW.order_id AND original.entry_type = 'PAYMENT' AND original.status = 'Completed') BEGIN SELECT RAISE(ABORT, 'refund or reversal must link to a completed original payment'); END")
            if inspector.has_table("audit_logs"):
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS audit_logs_immutable_update BEFORE UPDATE ON audit_logs BEGIN SELECT RAISE(ABORT, 'audit records are immutable'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS audit_logs_immutable_delete BEFORE DELETE ON audit_logs BEGIN SELECT RAISE(ABORT, 'audit records are immutable'); END")
            if inspector.has_table("orders"):
                order_columns = {column["name"] for column in inspector.get_columns("orders")}
                if {"payment_status", "total_amount"}.issubset(order_columns):
                    connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS orders_paid_total_immutable BEFORE UPDATE OF total_amount ON orders WHEN OLD.payment_status IN ('Paid', 'Refunded') AND NEW.total_amount != OLD.total_amount BEGIN SELECT RAISE(ABORT, 'settled order totals are immutable'); END")
                    connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS orders_paid_delete_blocked BEFORE DELETE ON orders WHEN OLD.payment_status IN ('Paid', 'Refunded') BEGIN SELECT RAISE(ABORT, 'settled orders cannot be deleted'); END")
                    connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS orders_payment_state_transition BEFORE UPDATE OF payment_status ON orders WHEN NOT (OLD.payment_status = NEW.payment_status OR (OLD.payment_status = 'Unpaid' AND NEW.payment_status = 'Paid') OR (OLD.payment_status = 'Paid' AND NEW.payment_status = 'Refunded')) BEGIN SELECT RAISE(ABORT, 'invalid payment state transition'); END")
            if inspector.has_table("order_items") and inspector.has_table("orders"):
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS order_items_paid_insert_blocked BEFORE INSERT ON order_items WHEN (SELECT payment_status FROM orders WHERE id = NEW.order_id) IN ('Paid', 'Refunded') BEGIN SELECT RAISE(ABORT, 'settled order items are immutable'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS order_items_paid_update_blocked BEFORE UPDATE ON order_items WHEN (SELECT payment_status FROM orders WHERE id = OLD.order_id) IN ('Paid', 'Refunded') OR (SELECT payment_status FROM orders WHERE id = NEW.order_id) IN ('Paid', 'Refunded') BEGIN SELECT RAISE(ABORT, 'settled order items are immutable'); END")
                connection.exec_driver_sql("CREATE TRIGGER IF NOT EXISTS order_items_paid_delete_blocked BEFORE DELETE ON order_items WHEN (SELECT payment_status FROM orders WHERE id = OLD.order_id) IN ('Paid', 'Refunded') BEGIN SELECT RAISE(ABORT, 'settled order items are immutable'); END")
