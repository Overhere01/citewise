"""Remove documents from the library and bring them back.

Removing moves a PDF out of data/raw/, with its Docling output from
data/processed/, into data/removed/<when>/ so a mistake can be undone; nothing
is deleted. Delete that folder in Finder to free the space for good. Either way
the index has to be rebuilt afterwards, which the Documents page does.
"""

import os
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import settings

SAMPLE = "fda-food-code-2026.pdf"  # the one document committed to the repo
STAMP = "%Y%m%d-%H%M%S"  # folder name per removal under data/removed/


def _parsed(stem: str, folder: Path) -> list[Path]:
    """The Docling output for a PDF with this stem, where it exists in folder."""
    return [p for p in (folder / f"{stem}.json", folder / f"{stem}.md") if p.exists()]


@dataclass(frozen=True)
class Removed:
    pdf: Path  # data/removed/<when>/<name>.pdf

    @property
    def name(self) -> str:
        return self.pdf.name

    @property
    def removed_at(self) -> datetime:
        try:
            return datetime.strptime(self.pdf.parent.name[:15], STAMP)
        except ValueError:  # a folder someone made by hand
            return datetime.fromtimestamp(self.pdf.stat().st_mtime)

    def label(self) -> str:
        return f"{self.name} (removed {self.removed_at:%Y-%m-%d %H:%M})"


def remove(names: list[str]) -> Path:
    """Move these PDFs (names in data/raw/) and their parsed copies into a new data/removed/ folder."""
    pdfs = [settings.RAW_DIR / n for n in names]
    for pdf in pdfs:
        if pdf.parent != settings.RAW_DIR or not pdf.is_file():
            raise FileNotFoundError(f"{pdf.name} isn't in {settings.RAW_DIR}")
    folder, n = settings.REMOVED_DIR / datetime.now().strftime(STAMP), 2
    while folder.exists():
        folder, n = settings.REMOVED_DIR / f"{datetime.now():{STAMP}}-{n}", n + 1
    folder.mkdir(parents=True)
    for pdf in pdfs:
        shutil.move(pdf, folder / pdf.name)
        for p in _parsed(pdf.stem, settings.PROCESSED_DIR):
            shutil.move(p, folder / p.name)
    return folder


def removed() -> list[Removed]:
    """Every removed PDF, newest removal first."""
    if not settings.REMOVED_DIR.exists():
        return []
    found = [Removed(p) for p in settings.REMOVED_DIR.glob("*/*.pdf")]
    return sorted(found, key=lambda r: (r.removed_at, r.name), reverse=True)


def restore(items: list[Removed]) -> list[str]:
    """Move these back into data/raw/ (and their parsed copies into data/processed/).

    Returns the names skipped because the library already has a file of that name.
    """
    skipped = []
    settings.RAW_DIR.mkdir(parents=True, exist_ok=True)
    settings.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for item in items:
        target = settings.RAW_DIR / item.name
        if target.exists():
            skipped.append(item.name)
            continue
        folder = item.pdf.parent
        shutil.move(item.pdf, target)
        for p in _parsed(item.pdf.stem, folder):
            os.replace(p, settings.PROCESSED_DIR / p.name)
        try:
            folder.rmdir()  # only once empty
        except OSError:
            pass
    return skipped
