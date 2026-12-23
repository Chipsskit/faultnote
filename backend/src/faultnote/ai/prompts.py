"""Prompts live in files, one folder for each version, and every answer stores the version it used."""

from functools import cache
from pathlib import Path


@cache
def load_prompt(directory: Path, version: str, name: str) -> str:
    return (directory / version / f"{name}.md").read_text(encoding="utf-8").strip()
