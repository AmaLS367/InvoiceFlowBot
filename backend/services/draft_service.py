from __future__ import annotations

import logging
import math
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Awaitable, Callable, Optional

from backend.domain.drafts import InvoiceDraft
from backend.domain.invoices import Invoice, InvoiceComment, InvoiceHeader, InvoiceItem
from backend.storage.db import to_iso

_HEADER_FIELDS = {
    "supplier": "supplier_name",
    "поставщик": "supplier_name",
    "client": "customer_name",
    "клиент": "customer_name",
    "date": "invoice_date",
    "дата": "invoice_date",
    "doc": "invoice_number",
    "number": "invoice_number",
    "номер": "invoice_number",
    "doc_number": "invoice_number",
    "total": "total_amount",
    "итого": "total_amount",
    "sum": "total_amount",
    "total_sum": "total_amount",
}
_ITEM_FIELDS = {
    "name": "description",
    "code": "sku",
    "qty": "quantity",
    "price": "unit_price",
    "total": "line_total",
}


def parse_date_str(date_str: str) -> date | None:
    """Parse date string to date object."""
    if not date_str:
        return None
    try:
        return date.fromisoformat(date_str)
    except (ValueError, TypeError):
        iso = to_iso(date_str)
        if iso:
            try:
                return date.fromisoformat(iso)
            except (ValueError, TypeError):
                pass
    return None


def parse_kv_string(raw: str) -> dict[str, str]:
    """Split assignments while keeping commas and spaces inside values."""
    result: dict[str, str] = {}
    for part in re.split(r";|[,\s]+(?=[^\W\d]\w*\s*=)", raw.strip()):
        if not part.strip():
            continue
        key, separator, value = part.partition("=")
        if not separator or not key.strip():
            raise ValueError(f"Expected a key=value assignment, got {part.strip()!r}")
        result[key.strip().lower()] = value.strip()
    return result


def _parse_decimal(key: str, value: str) -> Decimal:
    try:
        number = Decimal(value.replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid number for {key}: {value!r}") from exc
    if not number.is_finite() or not math.isfinite(float(number)):
        raise ValueError(f"Number for {key} must be finite: {value!r}")
    return number


def apply_header_updates(header: InvoiceHeader, updates: dict[str, str]) -> None:
    """Validate every header update before changing the draft."""
    validated: dict[str, str | date | Decimal | None] = {}
    for key, raw_value in updates.items():
        field = _HEADER_FIELDS.get(key)
        if field is None:
            raise ValueError(f"Unknown header field: {key!r}")
        value = raw_value.strip()
        if field == "invoice_date":
            parsed_date = parse_date_str(value)
            if value and parsed_date is None:
                raise ValueError(f"Invalid date: {value!r}")
            validated[field] = parsed_date
        elif field == "total_amount":
            validated[field] = _parse_decimal(key, value)
        else:
            validated[field] = value
    for field, parsed_value in validated.items():
        setattr(header, field, parsed_value)


def apply_item_updates(item: InvoiceItem, updates: dict[str, str]) -> None:
    """Validate every line item update before changing the draft."""
    validated: dict[str, str | Decimal] = {}
    for key, raw_value in updates.items():
        field = _ITEM_FIELDS.get(key)
        if field is None:
            raise ValueError(f"Unknown line item field: {key!r}")
        value = raw_value.strip()
        validated[field] = value if key in ("name", "code") else _parse_decimal(key, value)
    for field, parsed_value in validated.items():
        setattr(item, field, parsed_value)


def finalize_draft_invoice(
    draft: InvoiceDraft,
    auto_comment_factory: Optional[Callable[[float, float, float, str, str], str]] = None,
    placeholder: str = "—",
) -> Invoice:
    """
    Prepare the draft invoice for saving:
    1. Check for sum mismatch between items and header total; add auto-comment if mismatch >= 0.01.
    2. Add all pending draft user comments to the invoice.
    """
    invoice = draft.invoice

    header_sum = (
        float(invoice.header.total_amount) if invoice.header.total_amount is not None else 0.0
    )
    sum_items = sum(float(item.line_total) for item in invoice.items)
    diff = round(sum_items - header_sum, 2)

    if abs(diff) >= 0.01:
        doc_number = invoice.header.invoice_number or placeholder
        supplier = invoice.header.supplier_name or placeholder
        if auto_comment_factory is not None:
            auto_text = auto_comment_factory(sum_items, header_sum, diff, doc_number, supplier)
        else:
            try:
                from backend.handlers import texts

                auto_text = texts.auto_sum_mismatch_comment(
                    sum_items=sum_items,
                    header_sum=header_sum,
                    diff=diff,
                    doc_number=doc_number,
                    supplier=supplier,
                )
            except Exception:
                auto_text = (
                    f"[auto] Несходство суммы: по позициям {sum_items:.2f}, "
                    f"в шапке {header_sum:.2f}, разница {diff:+.2f}. "
                    f"Документ: {doc_number}, Поставщик: {supplier}."
                )
        existing_messages = [c.message for c in invoice.comments]
        if auto_text not in existing_messages:
            invoice.comments.append(InvoiceComment(message=auto_text))

    for comment_text in draft.comments:
        if isinstance(comment_text, str) and comment_text.strip():
            invoice.comments.append(InvoiceComment(message=comment_text.strip()))

    return invoice


class DraftService:
    def __init__(
        self,
        load_draft_func: Callable[[int], Awaitable[Optional[InvoiceDraft]]],
        save_draft_func: Callable[[int, InvoiceDraft], Awaitable[None]],
        delete_draft_func: Callable[[int], Awaitable[None]],
        logger: logging.Logger,
    ) -> None:
        self._load_draft_func = load_draft_func
        self._save_draft_func = save_draft_func
        self._delete_draft_func = delete_draft_func
        self._logger = logger

    async def get_current_draft(self, user_id: int) -> Optional[InvoiceDraft]:
        return await self._load_draft_func(user_id)

    async def set_current_draft(self, user_id: int, draft: InvoiceDraft) -> None:
        await self._save_draft_func(user_id, draft)

    async def clear_current_draft(self, user_id: int) -> None:
        await self._delete_draft_func(user_id)


__all__ = [
    "DraftService",
    "apply_header_updates",
    "apply_item_updates",
    "finalize_draft_invoice",
    "parse_date_str",
    "parse_kv_string",
]
