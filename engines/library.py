from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import List, Optional

from .models import ReferenceItem
from .styles import format_reference


class ReferenceLibrary:
    """EndNote-style persistent local reference library."""

    def __init__(self, storage_path: Path):
        self.storage_path = storage_path
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.storage_path.exists():
            self._save([])

    def _load(self) -> List[ReferenceItem]:
        try:
            data = json.loads(self.storage_path.read_text(encoding="utf-8"))
            return [ReferenceItem(**item) for item in data]
        except Exception:
            return []

    def _save(self, items: List[ReferenceItem]) -> None:
        payload = [item.model_dump() for item in items]
        self.storage_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def list_all(self, query: str = "", tag: str = "") -> List[ReferenceItem]:
        items = self._load()
        if tag:
            t_low = tag.lower()
            items = [r for r in items if any(t.lower() == t_low for t in r.tags)]
        if query:
            q = query.lower()
            items = [
                r for r in items
                if q in r.title.lower()
                or q in r.journal.lower()
                or q in (r.doi or "").lower()
                or q in " ".join(r.authors).lower()
                or q in (r.year or "")
            ]
        return items

    def add(self, item: ReferenceItem) -> ReferenceItem:
        items = self._load()
        if not item.id:
            item.id = str(uuid.uuid4())[:8]
        # Avoid exact DOI duplicates
        if item.doi:
            for existing in items:
                if existing.doi and existing.doi.lower() == item.doi.lower():
                    return existing
        item.index = len(items) + 1
        if not item.raw_text:
            item.raw_text = format_reference(item, "apa7", item.index)
        items.append(item)
        self._save(items)
        return item

    def add_many(self, new_items: List[ReferenceItem]) -> List[ReferenceItem]:
        added = []
        for it in new_items:
            added.append(self.add(it))
        return added

    def delete(self, ref_id: str) -> bool:
        items = self._load()
        filtered = [r for r in items if r.id != ref_id]
        if len(filtered) == len(items):
            return False
        for i, r in enumerate(filtered, 1):
            r.index = i
        self._save(filtered)
        return True

    def format_all(self, style_id: str) -> List[str]:
        items = self._load()
        return [format_reference(r, style_id, i) for i, r in enumerate(items, 1)]
