from __future__ import annotations

import json
from pathlib import Path

from .models import SupportCase


class Corpus:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self._cases = {case.case_id: case for case in map(SupportCase.model_validate, payload)}

    def list_cases(self) -> list[SupportCase]:
        return list(self._cases.values())

    def get(self, case_id: str) -> SupportCase:
        try:
            return self._cases[case_id]
        except KeyError as exc:
            raise KeyError(f"Unknown case: {case_id}") from exc
