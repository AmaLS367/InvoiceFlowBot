"""
Formatters for CLI output (JSON and Rich table presentation).
"""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal
from typing import Any, List, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from backend.domain.drafts import InvoiceDraft
from backend.domain.invoices import Invoice, InvoiceItem
from backend.handlers import texts
from backend.handlers.utils import format_money


def _decimal_to_float(val: Optional[Decimal]) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def item_to_dict(item: InvoiceItem, index: int = 1) -> dict[str, Any]:
    return {
        "index": index,
        "description": item.description,
        "sku": item.sku,
        "quantity": _decimal_to_float(item.quantity) or 0.0,
        "unit_price": _decimal_to_float(item.unit_price) or 0.0,
        "line_total": _decimal_to_float(item.line_total) or 0.0,
        "currency": item.currency,
        "review": list(item.review),
    }


def invoice_to_dict(invoice: Invoice) -> dict[str, Any]:
    header = invoice.header
    return {
        "header": {
            "invoice_number": header.invoice_number,
            "invoice_date": header.invoice_date.isoformat() if header.invoice_date else None,
            "due_date": header.due_date.isoformat() if header.due_date else None,
            "supplier_name": header.supplier_name,
            "supplier_tax_id": header.supplier_tax_id,
            "customer_name": header.customer_name,
            "customer_tax_id": header.customer_tax_id,
            "total_amount": _decimal_to_float(header.total_amount),
            "tax_amount": _decimal_to_float(header.tax_amount),
            "subtotal": _decimal_to_float(header.subtotal),
            "currency": header.currency,
        },
        "items": [item_to_dict(it, i) for i, it in enumerate(invoice.items, 1)],
        "comments": [c.message for c in invoice.comments],
        "review": list(invoice.review),
        "source": {
            "provider": invoice.source.provider if invoice.source else None,
            "file_path": invoice.source.file_path if invoice.source else None,
        }
        if invoice.source
        else None,
    }


def draft_to_dict(draft: InvoiceDraft) -> dict[str, Any]:
    return {
        "file_path": draft.path,
        "comments": list(draft.comments),
        "invoice": invoice_to_dict(draft.invoice),
    }


def to_json_str(data: Any, indent: int = 2) -> str:
    return json.dumps(data, indent=indent, ensure_ascii=False)


def items_to_csv(items: List[InvoiceItem]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["#", "Name", "Code", "Qty", "Price", "Total"])
    for idx, item in enumerate(items, 1):
        writer.writerow(
            [
                idx,
                item.description or "",
                item.sku or "",
                str(item.quantity),
                str(item.unit_price),
                str(item.line_total),
            ]
        )
    return buf.getvalue()


def render_draft_rich(draft: InvoiceDraft, console: Optional[Console] = None) -> None:
    c = console or Console()
    invoice = draft.invoice
    header = invoice.header

    # Header Panel
    date_str = header.invoice_date.isoformat() if header.invoice_date else texts.PLACEHOLDER
    total_str = (
        format_money(header.total_amount) if header.total_amount is not None else texts.PLACEHOLDER
    )

    header_text = (
        f"[bold cyan]{texts.t('HEADER_DOCUMENT')}:[/] {header.invoice_number or texts.PLACEHOLDER}\n"
        f"[bold cyan]{texts.t('HEADER_DATE')}:[/] {date_str}\n"
        f"[bold cyan]{texts.t('HEADER_SUPPLIER')}:[/] {header.supplier_name or texts.PLACEHOLDER}\n"
        f"[bold cyan]{texts.t('HEADER_CLIENT')}:[/] {header.customer_name or texts.PLACEHOLDER}\n"
        f"[bold yellow]{texts.t('HEADER_TOTAL')}:[/] {total_str}"
    )
    c.print(Panel(header_text, title="Invoice Draft", border_style="blue", expand=False))

    # Items Table
    if invoice.items:
        table = Table(title="Line Items", border_style="dim")
        table.add_column("#", justify="right", style="cyan", no_wrap=True)
        table.add_column("Description", style="white")
        table.add_column("Code", style="dim")
        table.add_column("Qty", justify="right")
        table.add_column("Price", justify="right")
        table.add_column("Total", justify="right", style="bold green")
        table.add_column("Review", style="red")

        for idx, item in enumerate(invoice.items, 1):
            review_notes = ", ".join(item.review) if item.review else ""
            table.add_row(
                str(idx),
                item.description or texts.PLACEHOLDER,
                item.sku or "",
                format_money(item.quantity),
                format_money(item.unit_price),
                format_money(item.line_total),
                review_notes,
            )
        c.print(table)
    else:
        c.print(f"[yellow]{texts.t('ITEMS_NOT_RECOGNIZED')}[/]")

    # Review warnings
    if invoice.review:
        c.print("\n[bold red]OCR Review Warnings:[/]")
        for rev in invoice.review:
            c.print(f" • [red]{rev}[/]")

    # Draft comments
    all_comments = list(draft.comments) + [c.message for c in invoice.comments]
    if all_comments:
        c.print("\n[bold magenta]Comments:[/]")
        for comment in all_comments:
            c.print(f" 💬 {comment}")


def render_invoices_rich(
    invoices: List[Invoice],
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    supplier: Optional[str] = None,
    console: Optional[Console] = None,
) -> None:
    c = console or Console()
    table = Table(
        title=f"Invoices ({from_date or 'Any'} to {to_date or 'Any'})",
        border_style="blue",
    )
    table.add_column("Date", style="cyan", no_wrap=True)
    table.add_column("Invoice #", style="bold")
    table.add_column("Supplier", style="white")
    table.add_column("Items", justify="right")
    table.add_column("Total", justify="right", style="bold green")
    table.add_column("Comments", style="dim")

    total_sum = 0.0
    for inv in invoices:
        d_str = (
            inv.header.invoice_date.isoformat() if inv.header.invoice_date else texts.PLACEHOLDER
        )
        amt = float(inv.header.total_amount) if inv.header.total_amount is not None else 0.0
        total_sum += amt
        comments_str = " | ".join(c.message for c in inv.comments if c.message)
        table.add_row(
            d_str,
            inv.header.invoice_number or texts.PLACEHOLDER,
            inv.header.supplier_name or texts.PLACEHOLDER,
            str(len(inv.items)),
            format_money(amt),
            comments_str,
        )

    c.print(table)
    c.print(
        f"[bold]{texts.t('INVOICES_TOTAL_LABEL')}:[/] [bold green]{format_money(total_sum)}[/]\n"
    )
