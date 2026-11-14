"""Standard-library CLI for WhatsApp Ask: import, list, transcript, search, context, export."""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from wa.context import estimate_tokens, format_message, format_transcript
from wa.export import to_csv, to_md, to_txt
from wa.search import BUDGET, find_excerpts
from wa.store import connect, get_context, get_messages, get_messages_by_id, import_chat, list_chats

DEFAULT_DB = os.environ.get("WA_DB", "data/wa.db")


def _parse_int_list(values: list[str] | None) -> list[int]:
    if not values:
        return []
    out = []
    for item in values:
        for part in item.split(","):
            part = part.strip()
            if part:
                try:
                    out.append(int(part))
                except ValueError as e:
                    raise ValueError(f"Expected integer ID, got {part!r}.") from e
    return out


def _parse_words(values: list[str]) -> list[str]:
    words = []
    for item in values:
        for part in item.split(","):
            word = part.strip().casefold()
            if word and word not in words:
                words.append(word)
    return words


def _validate_date(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        date.fromisoformat(value)
    except ValueError as e:
        raise ValueError(f"Invalid date {value!r}: expected YYYY-MM-DD.") from e
    return value


def _resolve_chat_ids(db, raw_chats: list[str] | None) -> list[int]:
    if raw_chats:
        return _parse_int_list(raw_chats)
    return [c["id"] for c in list_chats(db)]


def _cmd_import(db, args) -> int:
    path = Path(args.file)
    if not path.is_file():
        raise ValueError(f"File not found: {path}")
    chat_id = import_chat(db, path, name=args.name)
    chat = next(c for c in list_chats(db) if c["id"] == chat_id)
    print(f'Imported chat #{chat["id"]}: {chat["name"]} ({chat["message_count"]} messages)')
    return 0


def _cmd_list(db, _args) -> int:
    chats = list_chats(db)
    if not chats:
        print("No chats imported.")
        return 0
    for c in chats:
        first = (c["first_ts"] or "")[:10]
        last = (c["last_ts"] or "")[:10]
        span = f"{first} to {last}" if first else "empty"
        print(f"[#{c['id']}] {c['name']} | {c['message_count']} messages | {span}")
    return 0


def _cmd_transcript(db, args) -> int:
    chat_ids = _resolve_chat_ids(db, args.chats)
    date_from = _validate_date(args.date_from)
    date_to = _validate_date(args.date_to)
    rows = get_messages(db, chat_ids, date_from=date_from, date_to=date_to)
    if not rows:
        print("No messages found for the selection.", file=sys.stderr)
        return 0
    transcript = format_transcript(rows)
    print(transcript)
    print(f"# {len(rows)} messages (~{estimate_tokens(transcript):,} estimated tokens)", file=sys.stderr)
    return 0


def _cmd_search(db, args) -> int:
    chat_ids = _resolve_chat_ids(db, args.chats)
    date_from = _validate_date(args.date_from)
    date_to = _validate_date(args.date_to)
    words = _parse_words(args.words)
    if not words:
        raise ValueError("Provide at least one search word with --words.")
    sent = set(_parse_int_list(args.sent))
    rows = get_messages(db, chat_ids, date_from=date_from, date_to=date_to)
    if not rows:
        print("No messages found for the selection.", file=sys.stderr)
        return 0
    found = find_excerpts(rows, words, args.budget, sent=sent)
    if not found["messages"]:
        print(f"No matches found for: {', '.join(words)}", file=sys.stderr)
        return 0
    print(format_transcript(found["messages"]))
    summary = (
        f"# Search words: {', '.join(words)} | "
        f"{found['found']} matching messages | "
        f"{len(found['messages'])} messages returned (~{found['tokens']:,} estimated tokens)"
    )
    if found["left_out"]:
        summary += f" | {found['left_out']} left out by budget"
    print(summary, file=sys.stderr)
    return 0


def _cmd_context(db, args) -> int:
    rows = get_context(db, args.msg_id, before=args.before, after=args.after)
    if not rows:
        raise ValueError(f"Message #{args.msg_id} not found.")
    print(f"=== {rows[0]['chat_name']} ===")
    for m in rows:
        prefix = "> " if m["id"] == args.msg_id else "  "
        print(f"{prefix}{format_message(m)}")
    return 0


def _cmd_export(db, args) -> int:
    ids = _parse_int_list(args.ids)
    if not ids:
        raise ValueError("Provide at least one message ID with --ids.")
    rows = get_messages_by_id(db, ids)
    if not rows:
        raise ValueError("No messages found for the given IDs.")
    if args.format == "csv":
        content = to_csv(rows)
    elif args.format == "txt":
        content = to_txt(rows)
    else:
        content = to_md(rows, args.title)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(content.encode("utf-8"))
        print(f"Wrote {len(rows)} messages to {out_path}")
    else:
        sys.stdout.write(content)
    return 0


def build_parser() -> argparse.ArgumentParser:
    shared_db = argparse.ArgumentParser(add_help=False)
    shared_db.add_argument(
        "--db",
        default=argparse.SUPPRESS,
        help=f"Path to SQLite database (default: {DEFAULT_DB})",
    )

    parser = argparse.ArgumentParser(
        prog="python -m wa.cli",
        description="WhatsApp Ask CLI: import, search, inspect and export WhatsApp chats locally.",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB,
        help=f"Path to SQLite database (default: {DEFAULT_DB})",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_import = sub.add_parser("import", parents=[shared_db], help="Import a WhatsApp .txt or .zip export.")
    p_import.add_argument("file", help="Path to the WhatsApp export (.txt or .zip).")
    p_import.add_argument("--name", default=None, help="Override chat name (default: inferred from filename).")
    p_import.set_defaults(func=_cmd_import)

    p_list = sub.add_parser("list", parents=[shared_db], help="List imported chats with message counts and dates.")
    p_list.set_defaults(func=_cmd_list)

    p_transcript = sub.add_parser("transcript", parents=[shared_db], help="Print formatted [#ID] transcript.")
    p_transcript.add_argument("--chats", nargs="+", default=None, help="Chat IDs (comma- or space-separated). Default: all.")
    p_transcript.add_argument("--from", dest="date_from", default=None, help="Start date (YYYY-MM-DD, inclusive).")
    p_transcript.add_argument("--to", dest="date_to", default=None, help="End date (YYYY-MM-DD, inclusive).")
    p_transcript.set_defaults(func=_cmd_transcript)

    p_search = sub.add_parser("search", parents=[shared_db], help="IDF-ranked search returning excerpts with context.")
    p_search.add_argument("--chats", nargs="+", default=None, help="Chat IDs (comma- or space-separated). Default: all.")
    p_search.add_argument("--words", nargs="+", required=True, help="Search words/phrases (comma- or space-separated).")
    p_search.add_argument("--budget", type=int, default=BUDGET, help=f"Estimated token budget (default: {BUDGET}).")
    p_search.add_argument("--from", dest="date_from", default=None, help="Start date (YYYY-MM-DD, inclusive).")
    p_search.add_argument("--to", dest="date_to", default=None, help="End date (YYYY-MM-DD, inclusive).")
    p_search.add_argument("--sent", nargs="+", default=None, help="Message IDs already read (excluded from results).")
    p_search.set_defaults(func=_cmd_search)

    p_context = sub.add_parser("context", parents=[shared_db], help="Show a message with surrounding messages.")
    p_context.add_argument("msg_id", type=int, help="Message ID (without #).")
    p_context.add_argument("--before", type=int, default=2, help="Messages before (default: 2).")
    p_context.add_argument("--after", type=int, default=2, help="Messages after (default: 2).")
    p_context.set_defaults(func=_cmd_context)

    p_export = sub.add_parser("export", parents=[shared_db], help="Export selected message IDs to CSV, TXT or Markdown.")
    p_export.add_argument("--ids", nargs="+", required=True, help="Message IDs (comma- or space-separated).")
    p_export.add_argument("--format", choices=("csv", "txt", "md"), default="csv", help="Output format (default: csv).")
    p_export.add_argument("-o", "--output", default=None, help="Output file path (default: stdout).")
    p_export.add_argument("--title", default="Exported messages", help="Heading for Markdown export.")
    p_export.set_defaults(func=_cmd_export)

    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = build_parser()
    args = parser.parse_args(argv)
    db = connect(args.db)
    try:
        return args.func(db, args)
    except (ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    finally:
        db.close()


def launch_app() -> int:
    """Launch the Streamlit GUI (entry point for pipx / uvx)."""
    import importlib.util
    import subprocess

    spec = importlib.util.find_spec("app")
    app_path = Path(spec.origin) if spec and spec.origin else Path(__file__).resolve().parent.parent / "app.py"
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app_path), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
