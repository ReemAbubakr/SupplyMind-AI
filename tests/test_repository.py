"""Things that break outside Python: advertised shortcuts that do not exist, and Windows line endings in Linux containers."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]


def test_every_make_command_in_the_docs_exists():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    targets = set(re.findall(r"^([a-z][a-z-]*):", makefile, re.M))
    advertised = {t for f in DOCS for t in re.findall(r"`make ([a-z][a-z-]*)`", f.read_text(encoding="utf-8"))}
    assert advertised and advertised <= targets, advertised - targets
    phony = set(re.search(r"^\.PHONY:(.*)$", makefile, re.M)[1].split())
    assert phony == targets
    assert targets - {"help"} == set(re.findall(r"^\t@echo ([a-z-]+) - ", makefile, re.M))


def test_files_that_run_in_linux_containers_have_linux_line_endings():
    scripts = list((ROOT / "docker").rglob("*.sh"))
    assert scripts
    for file in [*scripts, ROOT / "Makefile"]:
        assert b"\r" not in file.read_bytes(), f"{file.name} needs LF line endings, see .gitattributes"
