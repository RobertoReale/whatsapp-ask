"""Package the WhatsApp Ask Agent Skill (SKILL.md + standard-library wa/ modules) into dist/whatsapp-ask-skill.zip."""

from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent.parent
SKILL_MD = ROOT / "skill" / "whatsapp-ask" / "SKILL.md"
LICENSE_FILE = ROOT / "LICENSE"
OUT_ZIP = ROOT / "dist" / "whatsapp-ask-skill.zip"

STDLIB_WA_FILES = [
    "wa/__init__.py",
    "wa/citations.py",
    "wa/cli.py",
    "wa/context.py",
    "wa/export.py",
    "wa/parser.py",
    "wa/search.py",
    "wa/store.py",
    "wa/system_prompt.txt",
]


def build_zip(output: Path = OUT_ZIP) -> Path:
    if not SKILL_MD.is_file():
        raise FileNotFoundError(f"Missing {SKILL_MD}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(SKILL_MD, "whatsapp-ask/SKILL.md")
        if LICENSE_FILE.is_file():
            zf.write(LICENSE_FILE, "whatsapp-ask/LICENSE")
        for rel in STDLIB_WA_FILES:
            src = ROOT / rel
            if not src.is_file():
                raise FileNotFoundError(f"Missing {src}")
            zf.write(src, f"whatsapp-ask/{rel}")
    return output


if __name__ == "__main__":
    zip_path = build_zip()
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    print(f"Built {zip_path.relative_to(ROOT)} ({zip_path.stat().st_size:,} bytes, {len(names)} files):")
    for n in names:
        print(f"  - {n}")
