"""
CLI command to list and filter saved invoices.
"""

from __future__ import annotations

from typing import Optional

import typer
from rich.console import Console

from backend.cli.context import CLIContext
from backend.cli.formatters import invoice_to_dict, render_invoices_rich, to_json_str
from backend.services.draft_service import parse_date_str

console = Console()
err_console = Console(stderr=True)


def list_invoices(
    ctx: CLIContext,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    supplier: Optional[str] = None,
) -> None:
    """List saved invoices with optional date range and supplier filter."""
    f_date = parse_date_str(from_date) if from_date else None
    t_date = parse_date_str(to_date) if to_date else None

    if from_date and f_date is None:
        if ctx.json_output:
            print(to_json_str({"error": f"Invalid from_date: {from_date}", "code": "INVALID_DATE"}))
        else:
            err_console.print(f"[bold red]Invalid from_date:[/] {from_date} (use YYYY-MM-DD)")
        raise typer.Exit(code=1)

    if to_date and t_date is None:
        if ctx.json_output:
            print(to_json_str({"error": f"Invalid to_date: {to_date}", "code": "INVALID_DATE"}))
        else:
            err_console.print(f"[bold red]Invalid to_date:[/] {to_date} (use YYYY-MM-DD)")
        raise typer.Exit(code=1)

    async def _fetch():
        return await ctx.container.invoice_service.list_invoices(
            user_id=ctx.user_id,
            from_date=f_date,
            to_date=t_date,
            supplier=supplier,
        )

    invoices = ctx.run(_fetch())

    if ctx.json_output:
        total_sum = sum(
            float(inv.header.total_amount)
            for inv in invoices
            if inv.header.total_amount is not None
        )
        print(
            to_json_str(
                {
                    "count": len(invoices),
                    "total_sum": round(total_sum, 2),
                    "invoices": [invoice_to_dict(inv) for inv in invoices],
                }
            )
        )
    else:
        render_invoices_rich(
            invoices=invoices,
            from_date=from_date,
            to_date=to_date,
            supplier=supplier,
            console=console,
        )
