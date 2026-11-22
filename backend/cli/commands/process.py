"""
CLI command to process an invoice file via OCR.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from backend.cli.context import CLIContext
from backend.cli.formatters import draft_to_dict, render_draft_rich, to_json_str
from backend.domain.drafts import InvoiceDraft
from backend.handlers import texts
from backend.services.file_service import FileProcessingError, normalize_invoice_file
from backend.services.invoice_service import DEFAULT_MAX_OCR_PAGES, EmptyOcrResultError

console = Console()
err_console = Console(stderr=True)


def process_invoice(
    ctx: CLIContext,
    file_path: str,
    fast: bool = True,
    max_pages: int = DEFAULT_MAX_OCR_PAGES,
) -> None:
    """Process an invoice file (PDF/Image) and create a review draft."""
    path_obj = Path(file_path)
    if not path_obj.exists():
        if ctx.json_output:
            print(to_json_str({"error": f"File not found: {file_path}", "code": "FILE_NOT_FOUND"}))
        else:
            err_console.print(f"[bold red]Error:[/] File not found: {file_path}")
        raise typer.Exit(code=1)

    source = path_obj.resolve()

    async def _run() -> InvoiceDraft:
        with normalize_invoice_file(source) as ocr_path:
            if not ctx.json_output:
                err_console.print(f"[dim]{texts.t('OCR_IN_PROGRESS')}[/]")
            invoice = await ctx.container.invoice_service.process_invoice_file(
                pdf_path=str(ocr_path),
                fast=fast,
                max_pages=max_pages,
            )
        if invoice.source is not None:
            invoice.source.file_path = str(source)
        draft = InvoiceDraft(
            invoice=invoice,
            path=str(source),
            raw_text="",
            comments=[],
        )
        await ctx.container.draft_service.set_current_draft(ctx.user_id, draft)
        return draft

    try:
        draft = ctx.run(_run())
    except FileProcessingError as exc:
        if ctx.json_output:
            print(to_json_str({"error": str(exc), "code": "FILE_PROCESSING_ERROR"}))
        else:
            err_console.print(f"[bold red]Processing error:[/] {exc}")
        raise typer.Exit(code=1) from exc
    except EmptyOcrResultError:
        if ctx.json_output:
            print(
                to_json_str(
                    {"error": "OCR produced no structured data", "code": "OCR_EMPTY_RESULT"}
                )
            )
        else:
            err_console.print(f"[bold red]{texts.t('OCR_EMPTY_RESULT')}[/]")
        raise typer.Exit(code=3)
    except Exception as e:
        if ctx.json_output:
            print(to_json_str({"error": str(e), "code": "OCR_FAILED"}))
        else:
            err_console.print(f"[bold red]OCR Failed:[/] {e}")
        raise typer.Exit(code=1)

    if ctx.json_output:
        print(
            to_json_str(
                {
                    "status": "ok",
                    "message": "Draft created successfully",
                    "draft": draft_to_dict(draft),
                }
            )
        )
    else:
        render_draft_rich(draft, console)
        console.print(
            "\n[green]Draft ready![/] Use [bold cyan]invoiceflow save[/] to confirm or "
            "[bold cyan]invoiceflow edit[/] to make changes."
        )
