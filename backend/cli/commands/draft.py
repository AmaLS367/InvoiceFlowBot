"""
CLI commands for draft operations (show, edit, edititem, comment, save, clear).
"""

from __future__ import annotations

import sqlite3
from typing import NoReturn, Optional

import typer
from rich.console import Console

from backend.cli.context import CLIContext
from backend.cli.formatters import (
    draft_to_dict,
    invoice_to_dict,
    item_to_dict,
    items_to_csv,
    render_draft_rich,
    to_json_str,
)
from backend.domain.drafts import InvoiceDraft
from backend.handlers import texts
from backend.services.draft_service import (
    apply_header_updates,
    apply_item_updates,
    finalize_draft_invoice,
    parse_kv_string,
)
from backend.storage.db_async import save_draft_as_invoice

console = Console()
err_console = Console(stderr=True)


def _invalid_update(ctx: CLIContext, exc: ValueError) -> NoReturn:
    if ctx.json_output:
        print(to_json_str({"error": str(exc), "code": "INVALID_UPDATE"}))
    else:
        err_console.print(f"Invalid update: {exc}", style="red", markup=False)
    raise typer.Exit(code=1) from exc


def _parse_updates(ctx: CLIContext, raw: Optional[str], **flags: Optional[str]) -> dict[str, str]:
    try:
        updates = parse_kv_string(raw) if raw else {}
    except ValueError as exc:
        _invalid_update(ctx, exc)
    updates.update({key: value for key, value in flags.items() if value is not None})
    return updates


def _no_active_draft(ctx: CLIContext) -> NoReturn:
    if ctx.json_output:
        print(to_json_str({"error": "No active draft found", "code": "NO_DRAFT"}))
    else:
        err_console.print(f"[bold yellow]{texts.t('NO_DRAFT_SEND_DOCUMENT')}[/]")
    raise typer.Exit(code=2)


def get_active_draft_or_exit(ctx: CLIContext) -> InvoiceDraft:
    draft = ctx.run(ctx.container.draft_service.get_current_draft(ctx.user_id))
    if draft is None:
        _no_active_draft(ctx)
    return draft


def draft_show(ctx: CLIContext, csv_export: bool = False) -> None:
    """Show the currently active invoice draft."""
    draft = get_active_draft_or_exit(ctx)

    if csv_export:
        print(items_to_csv(draft.invoice.items), end="")
        return

    if ctx.json_output:
        print(to_json_str(draft_to_dict(draft)))
    else:
        render_draft_rich(draft, console)


def draft_edit_header(
    ctx: CLIContext,
    supplier: Optional[str] = None,
    client: Optional[str] = None,
    date_val: Optional[str] = None,
    doc: Optional[str] = None,
    total: Optional[str] = None,
    raw: Optional[str] = None,
) -> None:
    """Edit header fields of the active draft."""
    draft = get_active_draft_or_exit(ctx)

    updates = _parse_updates(
        ctx, raw, supplier=supplier, client=client, date=date_val, doc=doc, total=total
    )

    if not updates:
        if ctx.json_output:
            print(
                to_json_str(
                    {
                        "error": "No updates specified. Use flags or --raw",
                        "code": "EMPTY_UPDATES",
                    }
                )
            )
        else:
            err_console.print(
                "[bold yellow]No updates specified.[/] Example: --supplier 'Acme' or --raw 'supplier=Acme; total=100'"
            )
        raise typer.Exit(code=1)

    try:
        apply_header_updates(draft.invoice.header, updates)
    except ValueError as exc:
        _invalid_update(ctx, exc)
    ctx.run(ctx.container.draft_service.set_current_draft(ctx.user_id, draft))

    if ctx.json_output:
        print(
            to_json_str(
                {
                    "status": "ok",
                    "message": "Header updated",
                    "header": invoice_to_dict(draft.invoice)["header"],
                }
            )
        )
    else:
        console.print(f"[bold green]{texts.t('HEADER_UPDATED')}[/]")


def draft_edit_item(
    ctx: CLIContext,
    index: int,
    name: Optional[str] = None,
    code: Optional[str] = None,
    qty: Optional[str] = None,
    price: Optional[str] = None,
    total: Optional[str] = None,
    raw: Optional[str] = None,
) -> None:
    """Edit a line item in the active draft (1-based index)."""
    draft = get_active_draft_or_exit(ctx)

    items = draft.invoice.items
    if index < 1 or index > len(items):
        if ctx.json_output:
            print(
                to_json_str(
                    {
                        "error": f"Item index {index} out of range (1..{len(items)})",
                        "code": "INDEX_OUT_OF_RANGE",
                    }
                )
            )
        else:
            err_console.print(f"[bold red]{texts.t('INDEX_OUT_OF_RANGE')}[/]")
        raise typer.Exit(code=1)

    item = items[index - 1]
    updates = _parse_updates(ctx, raw, name=name, code=code, qty=qty, price=price, total=total)

    if not updates:
        if ctx.json_output:
            print(
                to_json_str(
                    {
                        "error": "No updates specified. Use flags or --raw",
                        "code": "EMPTY_UPDATES",
                    }
                )
            )
        else:
            err_console.print(
                "[bold yellow]No updates specified.[/] Example: --qty 2 --price 15.50"
            )
        raise typer.Exit(code=1)

    try:
        apply_item_updates(item, updates)
    except ValueError as exc:
        _invalid_update(ctx, exc)
    ctx.run(ctx.container.draft_service.set_current_draft(ctx.user_id, draft))

    if ctx.json_output:
        print(
            to_json_str(
                {
                    "status": "ok",
                    "message": "Line item updated",
                    "item": item_to_dict(item, index),
                }
            )
        )
    else:
        console.print(f"[bold green]{texts.t('LINE_UPDATED')}[/]")


def draft_add_comment(ctx: CLIContext, comment: str) -> None:
    """Add a comment to the active draft."""
    comment_text = comment.strip()
    if not comment_text:
        if ctx.json_output:
            print(to_json_str({"error": "Comment cannot be empty", "code": "EMPTY_COMMENT"}))
        else:
            err_console.print(f"[bold yellow]{texts.t('COMMENT_USAGE')}[/]")
        raise typer.Exit(code=1)

    draft = get_active_draft_or_exit(ctx)
    draft.comments.append(comment_text)
    ctx.run(ctx.container.draft_service.set_current_draft(ctx.user_id, draft))

    if ctx.json_output:
        print(
            to_json_str(
                {
                    "status": "ok",
                    "message": "Comment added",
                    "comments": draft.comments,
                }
            )
        )
    else:
        console.print(f"[bold green]{texts.t('COMMENT_ADDED_SAVE_HINT')}[/]")


def draft_save(ctx: CLIContext) -> None:
    """Save the active draft into SQLite database and clear it."""
    try:
        inv_id = ctx.run(save_draft_as_invoice(ctx.user_id, finalize_draft_invoice))
    except sqlite3.Error as exc:
        if ctx.json_output:
            print(to_json_str({"error": str(exc), "code": "SAVE_FAILED"}))
        else:
            err_console.print(f"Save failed: {exc}", style="red", markup=False)
        raise typer.Exit(code=1) from exc
    if inv_id is None:
        _no_active_draft(ctx)

    if ctx.json_output:
        print(
            to_json_str(
                {
                    "status": "ok",
                    "invoice_id": inv_id,
                    "message": texts.save_success(inv_id),
                }
            )
        )
    else:
        console.print(f"[bold green]{texts.save_success(inv_id)}[/]")


def draft_clear(ctx: CLIContext) -> None:
    """Discard/clear the active draft."""
    ctx.run(ctx.container.draft_service.clear_current_draft(ctx.user_id))

    if ctx.json_output:
        print(to_json_str({"status": "ok", "message": "Draft cleared"}))
    else:
        console.print("[dim]Active draft cleared.[/]")
