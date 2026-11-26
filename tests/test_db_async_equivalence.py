from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from backend.domain.invoices import Invoice, InvoiceHeader, InvoiceItem, InvoiceSourceInfo
from backend.storage import db as storage_db
from backend.storage import db_async


def _make_simple_invoice(source_path: str = "") -> Invoice:
    header = InvoiceHeader(
        supplier_name="Test Supplier",
        customer_name="Test Client",
        invoice_number="INV-1",
        invoice_date=date(2024, 1, 1),
        total_amount=Decimal("1000.0"),
    )
    items = [
        InvoiceItem(
            description="Test Item",
            sku="001",
            quantity=Decimal("1.0"),
            unit_price=Decimal("1000.0"),
            line_total=Decimal("1000.0"),
        )
    ]
    source_info = InvoiceSourceInfo(
        file_path=source_path,
        provider="test",
    )
    return Invoice(
        header=header,
        items=items,
        comments=[],
        source=source_info,
    )


@pytest.mark.asyncio
async def test_save_invoice_domain_async_persists_data(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "test_async_db.sqlite"
    monkeypatch.setattr(storage_db, "DB_PATH", str(db_file), raising=True)
    monkeypatch.setattr("backend.storage.db_async.DB_PATH", str(db_file), raising=True)

    storage_db.init_db()

    invoice = _make_simple_invoice(source_path="tests/data/invoice.pdf")

    async_id = await db_async.save_invoice_domain_async(invoice, user_id=123)

    assert async_id > 0

    from_date = date(2023, 12, 31)
    to_date = date(2024, 1, 2)

    async_invoices = await db_async.fetch_invoices_domain_async(
        user_id=123,
        from_date=from_date,
        to_date=to_date,
        supplier=None,
    )

    assert len(async_invoices) == 1
    saved = async_invoices[0]
    assert saved.header.supplier_name == invoice.header.supplier_name
    assert saved.header.customer_name == invoice.header.customer_name
    assert saved.header.total_amount == invoice.header.total_amount
    assert len(saved.items) == len(invoice.items)
    assert saved.items[0].description == invoice.items[0].description


@pytest.mark.asyncio
async def test_fetch_invoices_domain_async_filters_by_user_and_date(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "test_async_db_fetch.sqlite"
    monkeypatch.setattr(storage_db, "DB_PATH", str(db_file), raising=True)
    monkeypatch.setattr("backend.storage.db_async.DB_PATH", str(db_file), raising=True)

    storage_db.init_db()

    base_date = date(2024, 1, 1)
    invoice1 = _make_simple_invoice()
    invoice2 = _make_simple_invoice()
    invoice2.header.invoice_date = base_date + timedelta(days=1)
    invoice2.header.supplier_name = "Other Supplier"

    await db_async.save_invoice_domain_async(invoice1, user_id=1)
    await db_async.save_invoice_domain_async(invoice2, user_id=1)
    await db_async.save_invoice_domain_async(_make_simple_invoice(), user_id=2)

    from_date = base_date
    to_date = base_date + timedelta(days=2)

    async_invoices = await db_async.fetch_invoices_domain_async(
        user_id=1,
        from_date=from_date,
        to_date=to_date,
        supplier=None,
    )

    assert len(async_invoices) == 2
    assert async_invoices[0].header.supplier_name == invoice1.header.supplier_name
    assert async_invoices[0].header.customer_name == invoice1.header.customer_name
    assert async_invoices[0].header.invoice_number == invoice1.header.invoice_number
    assert async_invoices[0].header.total_amount == invoice1.header.total_amount
    assert async_invoices[1].header.supplier_name == invoice2.header.supplier_name
