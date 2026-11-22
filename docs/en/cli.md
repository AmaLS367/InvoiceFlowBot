# CLI Usage Guide

InvoiceFlowBot features a full-fledged Command Line Interface (`invoiceflow` or `./cli.py`) with 100% parity to the Telegram bot. It is designed for terminal users (human interactive experience with Rich tables) and autonomous AI agents / automation scripts (deterministic JSON output, exit codes, and standard stream separation).

## Quick Start

You can run the CLI using either:
```bash
invoiceflow --help
# or via python directly
./cli.py --help
python cli.py --help
```

---

## Commands Overview

| Command | Telegram Equivalent | Description |
| :--- | :--- | :--- |
| `process <file>` | Document/Photo upload | Run OCR on PDF/Image and stage an active draft. |
| `show` | `/show` | Display the active draft (tables, JSON, or CSV). |
| `edit` | `/edit ...` | Edit header fields (supplier, client, date, doc, total). |
| `edititem <idx>` | `/edititem ...` | Edit a specific line item by 1-based index. |
| `comment "<text>"` | `/comment ...` | Add a comment to the active draft. |
| `save` | `/save` | Persist draft to SQLite (with auto sum check) and clear draft. |
| `clear` | — | Discard the active draft. |
| `invoices` | `/invoices ...` | Query saved invoices with date range and supplier filter. |
| `config lang [code]` | `/language` | View or set user interface language (`en`, `ru`, `de`, `es`, `fr`, `it`, `pt`). |
| `interactive` | — | Launch interactive terminal shell. |

---

## Agent-Friendly Features

Automated agents and pipelines can interact with `invoiceflow` programmatically:

1. **`--json` Flag**: Every command supports `--json` to output clean, structured JSON to `stdout`.
2. **Clean `stdout` / `stderr`**: All structured data goes to `stdout`. Diagnostic logs, OCR progress, and warnings go to `stderr`.
3. **Session & Draft Isolation**: Pass `--user-id <INT>` or set `INVOICEFLOW_USER_ID=<INT>` to keep separate draft states across concurrent workers or agents.
4. **Deterministic Exit Codes**:
   - `0`: Success.
   - `1`: Invalid arguments or processing error.
   - `2`: No active draft found.
   - `3`: OCR produced no structured data.

### Example Agent Workflow

```bash
# 1. Process an invoice file
invoiceflow process /path/to/invoice.pdf --user-id 42 --json

# 2. Inspect staged draft
invoiceflow show --user-id 42 --json

# 3. Edit header fields
invoiceflow edit --supplier "Acme Corp" --total 1250.00 --user-id 42 --json

# 4. Edit item 1
invoiceflow edititem 1 --qty 5 --price 250.00 --total 1250.00 --user-id 42 --json

# 5. Add a comment
invoiceflow comment "Validated by AI Agent" --user-id 42 --json

# 6. Save to database
invoiceflow save --user-id 42 --json
# Output: {"status": "ok", "invoice_id": 1, "message": "..."}

# 7. Query invoices
invoiceflow invoices --from 2025-01-01 --to 2025-12-31 --json
```

---

## Interactive Mode for Humans

For interactive terminal use:
```bash
invoiceflow interactive
```
This launches a guided menu to process files, inspect drafts, edit fields, add comments, query past invoices, and configure languages.
