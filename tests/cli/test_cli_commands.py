from __future__ import annotations

import asyncio
import csv
import io
import json
import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from PIL import Image
from typer.testing import CliRunner

from backend.cli.main import app, set_cli_container
from backend.core.container import create_app_container
from backend.domain.drafts import InvoiceDraft
from backend.domain.invoices import Invoice, InvoiceHeader, InvoiceItem
from backend.ocr.engine.types import ExtractionResult, Item
from backend.storage import db as storage_db

runner = CliRunner()


def _make_sample_invoice() -> Invoice:
    header = InvoiceHeader(
        supplier_name="Test Supplier",
        customer_name="Test Client",
        invoice_number="INV-100",
        invoice_date=date(2025, 2, 1),
        total_amount=Decimal("150.00"),
    )
    items = [
        InvoiceItem(
            description="Item 1",
            sku="SKU-1",
            quantity=Decimal("2"),
            unit_price=Decimal("50.00"),
            line_total=Decimal("100.00"),
        ),
        InvoiceItem(
            description="Item 2",
            sku="SKU-2",
            quantity=Decimal("1"),
            unit_price=Decimal("50.00"),
            line_total=Decimal("50.00"),
        ),
    ]
    return Invoice(header=header, items=items)


def _make_sample_draft() -> InvoiceDraft:
    return InvoiceDraft(
        invoice=_make_sample_invoice(),
        path="/tmp/sample.pdf",
        raw_text="",
        comments=["Initial comment"],
    )


@pytest.fixture()
def cli_test_env(tmp_path, monkeypatch):
    db_file = tmp_path / "test_cli.sqlite"
    monkeypatch.setattr(storage_db, "DB_PATH", str(db_file), raising=True)
    monkeypatch.setattr("backend.storage.db_async.DB_PATH", str(db_file), raising=True)
    monkeypatch.setattr("backend.storage.drafts_async.DB_PATH", str(db_file), raising=True)
    monkeypatch.setattr("backend.cli.context.DB_PATH", str(db_file), raising=True)

    storage_db.init_db()

    # Reset CLI container after test
    yield db_file
    set_cli_container(None)


def test_cli_show_no_draft(cli_test_env) -> None:
    result = runner.invoke(app, ["show", "--user-id", "101"])
    assert result.exit_code == 2
    assert "черновика" in result.output.lower() or "draft" in result.output.lower()

    # With JSON flag
    res_json = runner.invoke(app, ["show", "--user-id", "101", "--json"])
    assert res_json.exit_code == 2
    data = json.loads(res_json.output)
    assert data["code"] == "NO_DRAFT"


def test_cli_show_with_draft_and_csv(cli_test_env) -> None:
    container = create_app_container()
    set_cli_container(container)
    draft = _make_sample_draft()

    asyncio.run(container.draft_service.set_current_draft(102, draft))

    # Standard rich table
    result = runner.invoke(app, ["show", "--user-id", "102"])
    assert result.exit_code == 0
    assert "INV-100" in result.output
    assert "Test Supplier" in result.output

    # JSON export
    res_json = runner.invoke(app, ["show", "--user-id", "102", "--json"])
    assert res_json.exit_code == 0
    data = json.loads(res_json.output)
    assert data["invoice"]["header"]["invoice_number"] == "INV-100"
    assert len(data["invoice"]["items"]) == 2

    # CSV export
    res_csv = runner.invoke(app, ["show", "--user-id", "102", "--csv"])
    assert res_csv.exit_code == 0
    assert "Item 1" in res_csv.output
    assert "SKU-1" in res_csv.output


def test_cli_edit_header(cli_test_env) -> None:
    container = create_app_container()
    set_cli_container(container)
    draft = _make_sample_draft()
    asyncio.run(container.draft_service.set_current_draft(103, draft))

    # No updates flag error
    res_err = runner.invoke(app, ["edit", "--user-id", "103"])
    assert res_err.exit_code == 1

    # Edit with direct flags
    res = runner.invoke(
        app,
        [
            "edit",
            "--user-id",
            "103",
            "--supplier",
            "Updated Supplier",
            "--total",
            "999.99",
            "--json",
        ],
    )
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["header"]["supplier_name"] == "Updated Supplier"
    assert data["header"]["total_amount"] == 999.99

    # Edit with --raw string
    res_raw = runner.invoke(
        app,
        [
            "edit",
            "--user-id",
            "103",
            "--raw",
            "client=Acme Client; doc=DOC-999; date=2025-10-15",
            "--json",
        ],
    )
    assert res_raw.exit_code == 0
    data = json.loads(res_raw.output)
    assert data["header"]["customer_name"] == "Acme Client"
    assert data["header"]["invoice_number"] == "DOC-999"
    assert data["header"]["invoice_date"] == "2025-10-15"


def test_cli_edit_item(cli_test_env) -> None:
    container = create_app_container()
    set_cli_container(container)
    draft = _make_sample_draft()
    asyncio.run(container.draft_service.set_current_draft(104, draft))

    # Index out of range
    res_oob = runner.invoke(app, ["edititem", "99", "--user-id", "104", "--name", "Test"])
    assert res_oob.exit_code == 1

    # No updates flag error
    res_err = runner.invoke(app, ["edititem", "1", "--user-id", "104"])
    assert res_err.exit_code == 1

    # Update item 1 with flags
    res = runner.invoke(
        app,
        [
            "edititem",
            "1",
            "--user-id",
            "104",
            "--name",
            "Modified Item 1",
            "--qty",
            "5",
            "--price",
            "20",
            "--total",
            "100",
            "--json",
        ],
    )
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["item"]["description"] == "Modified Item 1"
    assert data["item"]["quantity"] == 5.0
    assert data["item"]["unit_price"] == 20.0

    # Update item 2 with --raw
    res_raw = runner.invoke(
        app,
        ["edititem", "2", "--user-id", "104", "--raw", "code=CODE-99; total=60.0", "--json"],
    )
    assert res_raw.exit_code == 0
    data = json.loads(res_raw.output)
    assert data["item"]["sku"] == "CODE-99"
    assert data["item"]["line_total"] == 60.0


def test_cli_comment(cli_test_env) -> None:
    container = create_app_container()
    set_cli_container(container)
    draft = _make_sample_draft()
    asyncio.run(container.draft_service.set_current_draft(105, draft))

    res = runner.invoke(app, ["comment", "Second comment added", "--user-id", "105", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert "Second comment added" in data["comments"]


def test_cli_save_draft(cli_test_env) -> None:
    container = create_app_container()
    set_cli_container(container)
    draft = _make_sample_draft()
    user_id = 106
    asyncio.run(container.draft_service.set_current_draft(user_id, draft))

    # Save active draft
    res = runner.invoke(app, ["save", "--user-id", str(user_id), "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["status"] == "ok"
    assert "invoice_id" in data
    assert data["invoice_id"] > 0

    # Draft should now be cleared
    saved_draft = asyncio.run(container.draft_service.get_current_draft(user_id))
    assert saved_draft is None

    # Saving again should report no draft
    res_empty = runner.invoke(app, ["save", "--user-id", str(user_id), "--json"])
    assert res_empty.exit_code == 2


def test_cli_clear_draft(cli_test_env) -> None:
    container = create_app_container()
    set_cli_container(container)
    draft = _make_sample_draft()
    asyncio.run(container.draft_service.set_current_draft(107, draft))

    res = runner.invoke(app, ["clear", "--user-id", "107", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["status"] == "ok"

    saved_draft = asyncio.run(container.draft_service.get_current_draft(107))
    assert saved_draft is None


def test_cli_invoices_list(cli_test_env) -> None:
    container = create_app_container()
    set_cli_container(container)

    # Save 2 invoices
    invoice = _make_sample_invoice()
    user_id = 108
    asyncio.run(container.invoice_service.save_invoice(invoice, user_id=user_id))
    asyncio.run(container.invoice_service.save_invoice(invoice, user_id=user_id))

    # Invalid dates
    res_bad_from = runner.invoke(app, ["invoices", "--from", "bad-date", "--json"])
    assert res_bad_from.exit_code == 1

    res_bad_to = runner.invoke(app, ["invoices", "--to", "bad-date", "--json"])
    assert res_bad_to.exit_code == 1

    # Valid listing (JSON)
    res_json = runner.invoke(app, ["invoices", "--user-id", str(user_id), "--json"])
    assert res_json.exit_code == 0
    data = json.loads(res_json.output)
    assert data["count"] >= 2
    assert data["total_sum"] >= 300.0

    # Valid listing (Text)
    res_txt = runner.invoke(app, ["invoices", "--user-id", str(user_id)])
    assert res_txt.exit_code == 0
    assert "INV-100" in res_txt.output


def test_cli_config_lang(cli_test_env) -> None:
    # Query current
    res_view = runner.invoke(app, ["config", "lang", "--user-id", "109", "--json"])
    assert res_view.exit_code == 0
    data = json.loads(res_view.output)
    assert "current_locale" in data

    # Set invalid
    res_bad = runner.invoke(app, ["config", "lang", "klingon", "--user-id", "109", "--json"])
    assert res_bad.exit_code == 1

    # Set valid (en)
    res_set = runner.invoke(app, ["config", "lang", "en", "--user-id", "109", "--json"])
    assert res_set.exit_code == 0
    data = json.loads(res_set.output)
    assert data["locale"] == "en"

    # Verify updated
    res_check = runner.invoke(app, ["config", "lang", "--user-id", "109", "--json"])
    assert res_check.exit_code == 0
    data_check = json.loads(res_check.output)
    assert data_check["current_locale"] == "en"


def test_cli_process_command(cli_test_env, tmp_path) -> None:
    container = create_app_container()
    set_cli_container(container)

    # Non-existent file
    res_nf = runner.invoke(app, ["process", "/path/to/missing.pdf", "--json"])
    assert res_nf.exit_code == 1

    # Mock OCR extraction
    test_pdf = tmp_path / "test.pdf"
    test_pdf.write_bytes(b"%PDF-1.4 dummy")

    def _mock_extraction():
        return ExtractionResult(
            document_id="doc-1",
            doc_number="INV-2025-01",
            supplier="Sample Supplier",
            client="Sample Customer",
            date="2025-03-01",
            total_sum=250.0,
            items=[
                Item(code="A1", name="Product A", qty=2.0, price=100.0, total=200.0),
                Item(code="B1", name="Product B", qty=1.0, price=50.0, total=50.0),
            ],
        )

    container.invoice_service._ocr_extractor = AsyncMock(return_value=_mock_extraction())

    res = runner.invoke(app, ["process", str(test_pdf), "--user-id", "110", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["status"] == "ok"
    assert data["draft"]["invoice"]["header"]["invoice_number"] == "INV-2025-01"


def test_cli_interactive_exit(cli_test_env) -> None:
    # Test that selecting 0 exits cleanly
    result = runner.invoke(app, ["interactive"], input="0\n")
    assert result.exit_code == 0
    assert "Goodbye" in result.output


@pytest.fixture()
def active_draft(cli_test_env) -> InvoiceDraft:
    draft = _make_sample_draft()
    asyncio.run(create_app_container().draft_service.set_current_draft(101, draft))
    return draft


@pytest.mark.regression
@pytest.mark.parametrize("extension", ["png", "jpg", "webp"])
@pytest.mark.parametrize("ocr_fails", [False, True], ids=["success", "ocr-failure"])
def test_cli_process_preserves_input_files(cli_test_env, tmp_path, extension, ocr_fails) -> None:
    source = tmp_path / f"scan.{extension}"
    with Image.new("RGB", (20, 20), "white") as image:
        image.save(source)
    original_bytes = source.read_bytes()

    sibling = source.with_suffix(".jpg")
    if sibling != source:
        sibling.write_bytes(b"Existing file at the conversion destination")
    sibling_bytes = sibling.read_bytes()

    ocr_inputs = []

    async def extract(file_path, fast, max_pages):
        ocr_inputs.append(Path(file_path))
        with Image.open(file_path) as image:
            assert image.format == "JPEG"
        if ocr_fails:
            raise RuntimeError("OCR unavailable")
        return ExtractionResult(document_id="doc-1", doc_number="INV-100")

    container = create_app_container()
    container.invoice_service._ocr_extractor = extract
    set_cli_container(container)
    result = runner.invoke(app, ["process", str(source), "--user-id", "101", "--json"])

    assert result.exit_code == (1 if ocr_fails else 0), result.output
    assert source.read_bytes() == original_bytes
    assert sibling.read_bytes() == sibling_bytes
    assert len(ocr_inputs) == 1
    assert ocr_inputs[0] != source
    assert not ocr_inputs[0].exists()
    if not ocr_fails:
        assert json.loads(result.stdout)["draft"]["file_path"] == str(source)
        saved = runner.invoke(app, ["save", "--user-id", "101", "--json"])
        assert saved.exit_code == 0, saved.output
        listed = runner.invoke(app, ["invoices", "--user-id", "101", "--json"])
        invoice = json.loads(listed.stdout)["invoices"][0]
        assert invoice["source"]["file_path"] == str(source)


@pytest.mark.regression
def test_cli_failed_save_rolls_back_and_retry_saves_once(cli_test_env, active_draft) -> None:
    with closing(sqlite3.connect(cli_test_env)) as db:
        db.execute(
            """
            CREATE TRIGGER reject_draft_delete BEFORE DELETE ON invoice_drafts
            BEGIN SELECT RAISE(ABORT, 'draft deletion failed'); END
            """
        )
        first = runner.invoke(app, ["save", "--user-id", "101", "--json"])
        assert first.exit_code == 1
        assert db.execute("SELECT count(*) FROM invoices").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM invoice_drafts").fetchone()[0] == 1
        assert json.loads(first.stdout)["code"] == "SAVE_FAILED"

        db.execute("DROP TRIGGER reject_draft_delete")
        retry = runner.invoke(app, ["save", "--user-id", "101", "--json"])
        assert retry.exit_code == 0, retry.output
        assert db.execute("SELECT count(*) FROM invoices").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM invoice_items").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM comments").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM invoice_drafts").fetchone()[0] == 0


@pytest.mark.regression
@pytest.mark.parametrize(
    "args",
    [
        ["edit", "--date", "2025-02-30"],
        ["edit", "--total", "oops"],
        ["edit", "--total", "NaN"],
        ["edit", "--total", "1e999"],
        ["edititem", "1", "--qty", "oops"],
        ["edititem", "1", "--price", "Infinity"],
        ["edit", "--raw", "supplier=Changed; typo=value"],
        ["edit", "--raw", "supplier=Changed; bad assignment"],
    ],
)
def test_cli_invalid_edits_return_json_and_keep_draft(active_draft, args) -> None:
    result = runner.invoke(app, [*args, "--user-id", "101", "--json"])

    assert result.exit_code == 1
    assert json.loads(result.stdout)["code"] == "INVALID_UPDATE"
    unchanged = asyncio.run(create_app_container().draft_service.get_current_draft(101))
    assert unchanged == active_draft


@pytest.mark.regression
def test_cli_raw_edit_preserves_decimal_commas_and_value_punctuation(active_draft) -> None:
    result = runner.invoke(
        app,
        [
            "edit",
            "--user-id",
            "101",
            "--json",
            "--raw",
            "supplier=Example, Inc.; total=125,50 client=Example Customer",
        ],
    )

    assert result.exit_code == 0, result.output
    header = json.loads(result.stdout)["header"]
    assert header["supplier_name"] == "Example, Inc."
    assert header["total_amount"] == 125.5
    assert header["customer_name"] == "Example Customer"


@pytest.mark.regression
def test_cli_csv_exports_exact_decimal_values(active_draft) -> None:
    item = active_draft.invoice.items[0]
    item.quantity = Decimal("1.375")
    item.unit_price = Decimal("123456789012345.67891")
    item.line_total = Decimal("0.000001")
    asyncio.run(create_app_container().draft_service.set_current_draft(101, active_draft))

    result = runner.invoke(app, ["show", "--csv", "--user-id", "101"])

    assert result.exit_code == 0, result.output
    rows = list(csv.reader(io.StringIO(result.stdout)))
    assert len(rows) == 3
    assert rows[1][3:] == ["1.375", "123456789012345.67891", "0.000001"]


@pytest.mark.regression
def test_cli_show_uses_saved_language_and_command_override(active_draft) -> None:
    configured = runner.invoke(app, ["config", "lang", "en", "--user-id", "101"])
    assert configured.exit_code == 0, configured.output

    saved = runner.invoke(app, ["show", "--user-id", "101"])
    override = runner.invoke(app, ["show", "--user-id", "101", "--lang", "de"])
    after_override = runner.invoke(app, ["show", "--user-id", "101"])

    assert "Supplier:" in saved.stdout
    assert "Lieferant:" in override.stdout
    assert after_override.stdout == saved.stdout


@pytest.mark.regression
def test_cli_interactive_language_change_applies_to_next_action(active_draft) -> None:
    result = runner.invoke(app, ["interactive", "--user-id", "101"], input="9\nen\n2\n0\n")

    assert result.exit_code == 0, result.output
    assert "Supplier:" in result.stdout
