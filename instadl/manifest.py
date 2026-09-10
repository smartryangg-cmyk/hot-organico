"""Registro do que já foi baixado, para retomar sem repetir downloads."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Dict, Iterable, Set

MANIFEST_NAME = "instadl-manifest.json"
VERSION = 1


class Manifest:
    """Índice em JSON com as chaves já baixadas, agrupadas por seção.

    Além das seções, mantém um conjunto global `media` para que um mesmo
    vídeo que aparece no feed e na aba de reels não seja baixado duas vezes.
    """

    def __init__(self, path: Path, data: Dict[str, Set[str]] | None = None) -> None:
        self.path = path
        self._data: Dict[str, Set[str]] = data or {}
        self._dirty = False

    @classmethod
    def load(cls, directory: Path) -> "Manifest":
        path = Path(directory) / MANIFEST_NAME
        data: Dict[str, Set[str]] = {}
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                raw = {}
            for section, keys in (raw.get("sections") or {}).items():
                if isinstance(keys, list):
                    data[section] = {str(k) for k in keys}
        return cls(path, data)

    def has(self, section: str, key: str) -> bool:
        return str(key) in self._data.get(section, set())

    def add(self, section: str, key: str) -> None:
        self._data.setdefault(section, set()).add(str(key))
        self._dirty = True

    def extend(self, section: str, keys: Iterable[str]) -> None:
        for key in keys:
            self.add(section, key)

    def count(self, section: str) -> int:
        return len(self._data.get(section, set()))

    def save(self, force: bool = False) -> None:
        if not self._dirty and not force:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": VERSION,
            "sections": {k: sorted(v) for k, v in sorted(self._data.items())},
        }
        # Escrita atômica: uma interrupção no meio não corrompe o índice.
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        self._dirty = False
