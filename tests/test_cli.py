import csv
import io
import zipfile
from pathlib import Path

from scripts.build_skill_zip import build_zip
from wa.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_import_and_list(tmp_path, capsys):
    db_path = tmp_path / "wa.db"
    assert main(["--db", str(db_path), "list"]) == 0
    assert "No chats imported." in capsys.readouterr().out

    assert main(["import", str(FIXTURES / "android_it.txt"), "--name", "Marco", "--db", str(db_path)]) == 0
    out = capsys.readouterr().out
    assert "Imported chat #1: Marco (150 messages)" in out

    assert main(["--db", str(db_path), "import", str(FIXTURES / "iphone_it.zip"), "--name", "Calcetto"]) == 0
    out = capsys.readouterr().out
    assert "Imported chat #2: Calcetto (16 messages)" in out

    assert main(["--db", str(db_path), "list"]) == 0
    out = capsys.readouterr().out
    assert "[#1] Marco | 150 messages | 2026-09-01 to 2026-09-26" in out
    assert "[#2] Calcetto | 16 messages | 2026-09-01 to 2026-09-03" in out


def test_import_missing_file_returns_error(tmp_path, capsys):
    db_path = tmp_path / "wa.db"
    assert main(["--db", str(db_path), "import", str(tmp_path / "missing.txt")]) == 1
    assert "File not found" in capsys.readouterr().err


def test_transcript_with_chat_and_date_filters(tmp_path, capsys):
    db_path = tmp_path / "wa.db"
    assert main(["--db", str(db_path), "import", str(FIXTURES / "english_us.txt"), "--name", "Bob"]) == 0
    capsys.readouterr()

    rc = main(["--db", str(db_path), "transcript", "--chats", "1", "--from", "2025-12-20", "--to", "2025-12-20"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "<source>Bob</source>" in captured.out
    assert "On my way" in captured.out
    assert "Merry Christmas" not in captured.out
    assert "2 messages" in captured.err


def test_transcript_invalid_date(tmp_path, capsys):
    db_path = tmp_path / "wa.db"
    assert main(["--db", str(db_path), "import", str(FIXTURES / "english_us.txt")]) == 0
    capsys.readouterr()

    assert main(["--db", str(db_path), "transcript", "--from", "not-a-date"]) == 1
    assert "Invalid date" in capsys.readouterr().err


def test_search_and_context_and_export(tmp_path, capsys):
    db_path = tmp_path / "wa.db"
    assert main(["--db", str(db_path), "import", str(FIXTURES / "android_it.txt"), "--name", "Marco"]) == 0
    capsys.readouterr()

    rc = main(["--db", str(db_path), "search", "--chats", "1", "--words", "affitto,Bianchi", "--budget", "100000"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "<source>Marco</source>" in captured.out
    assert "Bianchi" in captured.out
    assert "matching messages" in captured.err

    # Pick a known message ID by searching in context around #11 (650 a 720 euro in android_it.txt)
    rc = main(["--db", str(db_path), "context", "11", "--before", "1", "--after", "1"])
    assert rc == 0
    ctx_out = capsys.readouterr().out
    assert "=== Marco ===" in ctx_out
    assert "> [#11]" in ctx_out
    assert "  [#10]" in ctx_out
    assert "  [#12]" in ctx_out

    # Export CSV to file
    csv_out = tmp_path / "out.csv"
    rc = main(["--db", str(db_path), "export", "--ids", "11,12", "--format", "csv", "-o", str(csv_out)])
    assert rc == 0
    assert "Wrote 2 messages" in capsys.readouterr().out
    with csv_out.open("r", encoding="utf-8", newline="") as f:
        raw = f.read()
    assert raw.startswith("\ufeffchat;date;time;sender;text;id\r\n")
    rows = list(csv.reader(io.StringIO(raw.removeprefix("\ufeff"), newline=""), delimiter=";"))
    assert len(rows) == 3
    assert rows[1][5] == "11" and rows[2][5] == "12"

    # Export Markdown to stdout
    rc = main(["--db", str(db_path), "export", "--ids", "11", "--format", "md", "--title", "Rent messages"])
    assert rc == 0
    md_out = capsys.readouterr().out
    assert md_out.startswith("# Rent messages\n")
    assert "`#11`" in md_out

    # Export TXT to stdout
    rc = main(["--db", str(db_path), "export", "--ids", "11", "--format", "txt"])
    assert rc == 0
    txt_out = capsys.readouterr().out
    assert "=== Marco ===" in txt_out


def test_context_and_export_errors(tmp_path, capsys):
    db_path = tmp_path / "wa.db"
    assert main(["--db", str(db_path), "import", str(FIXTURES / "english_us.txt")]) == 0
    capsys.readouterr()

    assert main(["--db", str(db_path), "context", "999999"]) == 1
    assert "not found" in capsys.readouterr().err

    assert main(["--db", str(db_path), "export", "--ids", "999999"]) == 1
    assert "No messages found" in capsys.readouterr().err


def test_search_excludes_sent_and_transcript_defaults_to_all_chats(tmp_path, capsys):
    db_path = tmp_path / "wa.db"
    assert main(["--db", str(db_path), "import", str(FIXTURES / "english_us.txt"), "--name", "Bob"]) == 0
    capsys.readouterr()

    assert main(["--db", str(db_path), "transcript"]) == 0
    out = capsys.readouterr().out
    assert "<source>Bob</source>" in out and "Merry Christmas" in out

    # All 10 messages have IDs 1..10; excluding 1..10 leaves nothing new
    assert main(["--db", str(db_path), "search", "--words", "Christmas", "--sent", "1,2,3,4,5,6,7,8,9,10"]) == 0
    assert "No matches found" in capsys.readouterr().err


def test_build_skill_zip(tmp_path):
    out = build_zip(tmp_path / "skill.zip")
    assert out.is_file()
    with zipfile.ZipFile(out) as zf:
        names = set(zf.namelist())
    assert "whatsapp-ask/SKILL.md" in names
    assert "whatsapp-ask/wa/cli.py" in names
    assert "whatsapp-ask/wa/system_prompt.txt" in names
    assert not any("engines/" in n for n in names)
