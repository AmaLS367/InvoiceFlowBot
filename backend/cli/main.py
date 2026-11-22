"""
Main CLI entry point for InvoiceFlowBot.
"""

from __future__ import annotations

import logging
from typing import Optional

import typer

from backend.cli.commands.config import config_lang
from backend.cli.commands.draft import (
    draft_add_comment,
    draft_clear,
    draft_edit_header,
    draft_edit_item,
    draft_save,
    draft_show,
)
from backend.cli.commands.interactive import run_interactive
from backend.cli.commands.invoices import list_invoices
from backend.cli.commands.process import process_invoice
from backend.cli.context import CLIContext
from backend.core.container import AppContainer
from backend.services.invoice_service import DEFAULT_MAX_OCR_PAGES

# Suppress noisy library logs on startup
for _noisy in ("alembic", "aiosqlite", "asyncio"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

app = typer.Typer(
    name="invoiceflow",
    help="InvoiceFlow CLI: Terminal interface for invoice OCR, review, and storage.",
    no_args_is_help=True,
)

# Sub-command groups
draft_app = typer.Typer(help="Manage and edit active invoice drafts.")
config_app = typer.Typer(help="Configuration and user settings.")
app.add_typer(draft_app, name="draft")
app.add_typer(config_app, name="config")

_global_container: Optional[AppContainer] = None


def set_cli_container(container: Optional[AppContainer]) -> None:
    """Helper for testing to inject custom/fake containers."""
    global _global_container
    _global_container = container


def _make_context(
    user_id: Optional[int],
    lang: Optional[str],
    json_output: bool,
) -> CLIContext:
    ctx = CLIContext(
        user_id=user_id,
        lang=lang,
        json_output=json_output,
        container=_global_container,
    )
    ctx.init()
    return ctx


# -------------------------------------------------------------------------
# Root Commands
# -------------------------------------------------------------------------


@app.command("process")
def cmd_process(
    file_path: str = typer.Argument(..., help="Path to invoice PDF or image file"),
    fast: bool = typer.Option(True, "--fast/--no-fast", help="Use fast OCR mode"),
    max_pages: int = typer.Option(DEFAULT_MAX_OCR_PAGES, "--max-pages", help="Max pages to OCR"),
    user_id: Optional[int] = typer.Option(
        None, "--user-id", "-u", help="User/Agent ID for draft state"
    ),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """Process an invoice file (PDF/Image) via OCR and stage an active draft."""
    ctx = _make_context(user_id, lang, json_output)
    ctx.execute(process_invoice, file_path=file_path, fast=fast, max_pages=max_pages)


@app.command("show")
def cmd_show(
    csv_export: bool = typer.Option(False, "--csv", help="Export line items to CSV"),
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """Display the active invoice draft."""
    ctx = _make_context(user_id, lang, json_output)
    ctx.execute(draft_show, csv_export=csv_export)


@app.command("edit")
def cmd_edit(
    supplier: Optional[str] = typer.Option(None, "--supplier", help="Supplier name"),
    client: Optional[str] = typer.Option(None, "--client", help="Client name"),
    date_val: Optional[str] = typer.Option(None, "--date", help="Invoice date (YYYY-MM-DD)"),
    doc: Optional[str] = typer.Option(None, "--doc", help="Invoice/document number"),
    total: Optional[str] = typer.Option(None, "--total", help="Total invoice sum"),
    raw: Optional[str] = typer.Option(
        None, "--raw", help="Raw key=val assignments (e.g. 'supplier=Acme; total=123.45')"
    ),
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """Edit header fields of the active draft."""
    ctx = _make_context(user_id, lang, json_output)
    ctx.execute(
        draft_edit_header,
        supplier=supplier,
        client=client,
        date_val=date_val,
        doc=doc,
        total=total,
        raw=raw,
    )


@app.command("edititem")
def cmd_edititem(
    index: int = typer.Argument(..., help="1-based item index"),
    name: Optional[str] = typer.Option(None, "--name", help="Item description"),
    code: Optional[str] = typer.Option(None, "--code", help="Item SKU/Code"),
    qty: Optional[str] = typer.Option(None, "--qty", help="Item quantity"),
    price: Optional[str] = typer.Option(None, "--price", help="Item unit price"),
    total: Optional[str] = typer.Option(None, "--total", help="Item line total"),
    raw: Optional[str] = typer.Option(
        None, "--raw", help="Raw key=val assignments (e.g. 'qty=5; price=10.0')"
    ),
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """Edit a line item in the active draft."""
    ctx = _make_context(user_id, lang, json_output)
    ctx.execute(
        draft_edit_item,
        index=index,
        name=name,
        code=code,
        qty=qty,
        price=price,
        total=total,
        raw=raw,
    )


@app.command("comment")
def cmd_comment(
    text: str = typer.Argument(..., help="Comment text to add to the draft"),
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """Add a review comment to the active draft."""
    ctx = _make_context(user_id, lang, json_output)
    ctx.execute(draft_add_comment, comment=text)


@app.command("save")
def cmd_save(
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """Save the confirmed active draft into the database."""
    ctx = _make_context(user_id, lang, json_output)
    ctx.execute(draft_save)


@app.command("clear")
def cmd_clear(
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """Clear/discard the active draft."""
    ctx = _make_context(user_id, lang, json_output)
    ctx.execute(draft_clear)


@app.command("invoices")
def cmd_invoices(
    from_date: Optional[str] = typer.Option(None, "--from", "-f", help="Start date (YYYY-MM-DD)"),
    to_date: Optional[str] = typer.Option(None, "--to", "-t", help="End date (YYYY-MM-DD)"),
    supplier: Optional[str] = typer.Option(None, "--supplier", "-s", help="Supplier filter"),
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """List saved invoices by date period and optional supplier."""
    ctx = _make_context(user_id, lang, json_output)
    ctx.execute(list_invoices, from_date=from_date, to_date=to_date, supplier=supplier)


@app.command("interactive")
def cmd_interactive(
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Language override"),
) -> None:
    """Launch interactive terminal menu."""
    ctx = _make_context(user_id, lang, json_output=False)
    run_interactive(ctx)


# -------------------------------------------------------------------------
# Sub-command group: draft
# -------------------------------------------------------------------------

draft_app.command("show")(cmd_show)
draft_app.command("edit")(cmd_edit)
draft_app.command("edit-item")(cmd_edititem)
draft_app.command("comment")(cmd_comment)
draft_app.command("save")(cmd_save)
draft_app.command("clear")(cmd_clear)

# -------------------------------------------------------------------------
# Sub-command group: config
# -------------------------------------------------------------------------


@config_app.command("lang")
def cmd_config_lang(
    locale: Optional[str] = typer.Argument(None, help="Locale to set: ru, en, de, es, fr, it, pt"),
    user_id: Optional[int] = typer.Option(None, "--user-id", "-u", help="User/Agent ID"),
    json_output: bool = typer.Option(False, "--json", help="Output pure JSON for agents"),
) -> None:
    """View or update user interface language."""
    ctx = _make_context(user_id, lang=None, json_output=json_output)
    ctx.execute(config_lang, locale=locale)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
