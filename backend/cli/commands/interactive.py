"""
Interactive REPL / shell mode for human users in terminal.
"""

from __future__ import annotations

import typer
from rich.console import Console
from rich.prompt import Prompt

from backend.cli.commands.config import config_lang
from backend.cli.commands.draft import (
    draft_add_comment,
    draft_clear,
    draft_edit_header,
    draft_edit_item,
    draft_save,
    draft_show,
)
from backend.cli.commands.invoices import list_invoices
from backend.cli.commands.process import process_invoice
from backend.cli.context import CLIContext

console = Console()


def run_interactive(ctx: CLIContext) -> None:
    """Run interactive terminal session for human users."""
    console.print("\n[bold cyan]=== Welcome to InvoiceFlowBot CLI ===[/]\n")

    while True:
        console.print("[bold yellow]Menu options:[/]")
        console.print("  [cyan]1[/]. Process invoice file (PDF/Image)")
        console.print("  [cyan]2[/]. View active draft (/show)")
        console.print("  [cyan]3[/]. Edit draft header (/edit)")
        console.print("  [cyan]4[/]. Edit draft line item (/edititem)")
        console.print("  [cyan]5[/]. Add comment to draft (/comment)")
        console.print("  [cyan]6[/]. Save draft to database (/save)")
        console.print("  [cyan]7[/]. Discard/clear active draft")
        console.print("  [cyan]8[/]. List saved invoices (/invoices)")
        console.print("  [cyan]9[/]. Language settings (/language)")
        console.print("  [cyan]0[/]. Exit")

        choice = Prompt.ask("\nSelect an action", default="0")

        if choice == "0" or choice.lower() in ("q", "exit", "quit"):
            console.print("[dim]Goodbye![/]")
            break

        try:
            if choice == "1":
                file_path = Prompt.ask("Enter path to invoice PDF or image")
                if file_path:
                    ctx.execute(process_invoice, file_path=file_path)
            elif choice == "2":
                ctx.execute(draft_show)
            elif choice == "3":
                console.print("[dim]Enter updates (leave blank to skip field):[/]")
                raw = Prompt.ask(
                    "Or enter raw update string (e.g. supplier=ACME; total=123.45)",
                    default="",
                )
                if raw:
                    ctx.execute(draft_edit_header, raw=raw)
                else:
                    supplier = Prompt.ask("Supplier", default="") or None
                    client = Prompt.ask("Client", default="") or None
                    doc = Prompt.ask("Document #", default="") or None
                    date_val = Prompt.ask("Date (YYYY-MM-DD)", default="") or None
                    total = Prompt.ask("Total amount", default="") or None
                    ctx.execute(
                        draft_edit_header,
                        supplier=supplier,
                        client=client,
                        date_val=date_val,
                        doc=doc,
                        total=total,
                    )
            elif choice == "4":
                idx_str = Prompt.ask("Line item index (starting at 1)")
                try:
                    idx = int(idx_str)
                except ValueError:
                    console.print("[red]Invalid index[/]")
                    continue
                raw = Prompt.ask(
                    "Raw update string (e.g. qty=2; price=10.5) or leave blank",
                    default="",
                )
                if raw:
                    ctx.execute(draft_edit_item, index=idx, raw=raw)
                else:
                    name = Prompt.ask("Description", default="") or None
                    code = Prompt.ask("SKU / Code", default="") or None
                    qty = Prompt.ask("Quantity", default="") or None
                    price = Prompt.ask("Unit price", default="") or None
                    total = Prompt.ask("Line total", default="") or None
                    ctx.execute(
                        draft_edit_item,
                        index=idx,
                        name=name,
                        code=code,
                        qty=qty,
                        price=price,
                        total=total,
                    )
            elif choice == "5":
                comment = Prompt.ask("Enter comment")
                if comment:
                    ctx.execute(draft_add_comment, comment=comment)
            elif choice == "6":
                ctx.execute(draft_save)
            elif choice == "7":
                confirm = Prompt.ask(
                    "Are you sure you want to discard the active draft? (y/n)", default="n"
                )
                if confirm.lower() == "y":
                    ctx.execute(draft_clear)
            elif choice == "8":
                f_date = Prompt.ask("From date (YYYY-MM-DD, optional)", default="") or None
                t_date = Prompt.ask("To date (YYYY-MM-DD, optional)", default="") or None
                supplier = Prompt.ask("Supplier substring filter (optional)", default="") or None
                ctx.execute(list_invoices, from_date=f_date, to_date=t_date, supplier=supplier)
            elif choice == "9":
                locale = (
                    Prompt.ask("Choose language (ru, en, de, es, fr, it, pt)", default="") or None
                )
                ctx.execute(config_lang, locale=locale)
            else:
                console.print("[red]Unknown choice. Please try again.[/]")
        except typer.Exit:
            pass
        except Exception as e:
            console.print(f"[bold red]Error:[/] {e}")

        console.print("\n" + "—" * 40 + "\n")
