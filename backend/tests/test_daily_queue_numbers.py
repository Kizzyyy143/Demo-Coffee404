import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
import schemas
from routers import orders


class DailyQueueNumberTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False, "timeout": 30},
            poolclass=StaticPool,
        )
        models.Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(autoflush=False, bind=self.engine)
        self.db = self.Session()
        self.product = models.Product(name="Queue test coffee", price=4.0, is_available=True)
        self.db.add(self.product)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def make_order(self):
        return orders.create_order(
            schemas.OrderCreate(
                customer_name="Queue test",
                payment_method="Cash",
                items=[schemas.OrderItemCreate(product_id=self.product.id, quantity=1, size="Medium")],
            ),
            self.db,
            None,
        )

    def test_first_and_second_order_receive_sequential_queue_numbers(self):
        first = self.make_order()
        second = self.make_order()
        self.assertEqual((first.queue_number, second.queue_number), (1, 2))
        self.assertEqual(first.order_number, f"ORD-{first.business_date:%Y%m%d}-001")
        self.assertNotEqual(first.id, second.id)

    def test_new_business_date_starts_at_one(self):
        self.assertEqual(orders._allocate_daily_queue_number(self.db, date(2026, 12, 30)), 1)
        self.assertEqual(orders._allocate_daily_queue_number(self.db, date(2026, 12, 30)), 2)
        self.assertEqual(orders._allocate_daily_queue_number(self.db, date(2026, 12, 31)), 1)

    def test_cancelled_order_number_is_not_reused(self):
        first = self.make_order()
        first.status = "Cancelled"
        self.db.commit()
        second = self.make_order()
        self.assertEqual((first.queue_number, second.queue_number), (1, 2))

    def test_concurrent_allocations_are_unique_and_sequential(self):
        path = __file__.rsplit("\\", 1)[0] + f"\\.queue_concurrency_{uuid.uuid4().hex}.sqlite"
        engine = create_engine(URL.create("sqlite", database=path), connect_args={"timeout": 30})
        try:
            models.Base.metadata.create_all(bind=engine)
            Session = sessionmaker(autoflush=False, bind=engine)
            business_date = date(2026, 12, 30)

            def allocate_one(_):
                session = Session()
                try:
                    number = orders._allocate_daily_queue_number(session, business_date)
                    session.commit()
                    return number
                finally:
                    session.close()

            with ThreadPoolExecutor(max_workers=8) as pool:
                allocated = list(pool.map(allocate_one, range(24)))
            self.assertEqual(sorted(allocated), list(range(1, 25)))
        finally:
            engine.dispose()
            try:
                import os
                os.remove(path)
            except FileNotFoundError:
                pass

    def test_concurrent_order_creation_assigns_distinct_queue_numbers(self):
        path = __file__.rsplit("\\", 1)[0] + f"\\.queue_orders_{uuid.uuid4().hex}.sqlite"
        engine = create_engine(URL.create("sqlite", database=path), connect_args={"timeout": 30})
        try:
            models.Base.metadata.create_all(bind=engine)
            Session = sessionmaker(autoflush=False, bind=engine)
            setup = Session()
            product = models.Product(name="Concurrent order coffee", price=4.0, is_available=True)
            setup.add(product)
            setup.commit()
            product_id = product.id
            setup.close()

            def create_one(_):
                session = Session()
                try:
                    order = orders.create_order(
                        schemas.OrderCreate(
                            customer_name="Queue test",
                            payment_method="Cash",
                            items=[schemas.OrderItemCreate(product_id=product_id, quantity=1, size="Medium")],
                        ),
                        session,
                        None,
                    )
                    return order.queue_number
                finally:
                    session.close()

            with ThreadPoolExecutor(max_workers=8) as pool:
                allocated = list(pool.map(create_one, range(16)))
            self.assertEqual(sorted(allocated), list(range(1, 17)))
        finally:
            engine.dispose()
            try:
                import os
                os.remove(path)
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    unittest.main()
