"""
CLI commands for configuration (language preferences).
"""

from __future__ import annotations

from typing import Optional

import typer
from rich.console import Console

from backend.cli.context import CLIContext
from backend.cli.formatters import to_json_str
from backend.handlers import texts

console = Console()
err_console = Console(stderr=True)


def config_lang(ctx: CLIContext, locale: Optional[str] = None) -> None:
    """View or set user interface language (e.g. en, ru, de, es, fr, it, pt)."""
    if locale is None:

        async def _get():
            return await ctx.user_lang_storage.get(ctx.user_id)

        saved = ctx.run(_get())
        current = saved or texts.DEFAULT_LOCALE
        if ctx.json_output:
            print(
                to_json_str(
                    {
                        "current_locale": current,
                        "language": texts.LANGUAGES.get(current, current),
                        "supported": texts.LANGUAGES,
                    }
                )
            )
        else:
            console.print(
                f"Current language: [bold cyan]{current}[/] ({texts.LANGUAGES.get(current, current)})\n"
                f"Supported: {', '.join(texts.LANGUAGES.keys())}"
            )
        return

    loc = locale.lower().strip()
    if loc not in texts.LANGUAGES:
        if ctx.json_output:
            print(
                to_json_str(
                    {
                        "error": f"Unsupported locale: {locale}",
                        "supported": list(texts.LANGUAGES.keys()),
                        "code": "UNSUPPORTED_LOCALE",
                    }
                )
            )
        else:
            err_console.print(
                f"[bold red]Unsupported locale:[/] {locale}\n"
                f"Supported options: {', '.join(texts.LANGUAGES.keys())}"
            )
        raise typer.Exit(code=1)

    ctx.run(ctx.set_language(loc))

    if ctx.json_output:
        print(
            to_json_str(
                {
                    "status": "ok",
                    "locale": loc,
                    "language": texts.LANGUAGES[loc],
                    "message": f"Language set to {texts.LANGUAGES[loc]}",
                }
            )
        )
    else:
        console.print(f"[bold green]Language set to {texts.LANGUAGES[loc]} ({loc})[/]")
