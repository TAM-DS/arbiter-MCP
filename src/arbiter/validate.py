"""Check local model output before it goes back to the host agent.

Validation is static. Arbiter never executes model output: code is parsed, not run.
A failed check sends the subtask back to the host instead of returning bad work.
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass

CODE_KINDS = {"unit_tests", "rename", "format", "type_hints", "boilerplate", "docstring"}
JSON_KINDS = {"convert"}

_FENCE = re.compile(r"```[a-zA-Z0-9_+-]*\n(.*?)```", re.S)


@dataclass
class Validation:
    ok: bool
    check: str
    detail: str
    output: str

    def to_dict(self) -> dict[str, object]:
        return {"ok": self.ok, "check": self.check, "detail": self.detail}


def extract_code(text: str) -> str:
    blocks = _FENCE.findall(text)
    return max(blocks, key=len).strip() if blocks else text.strip()


def validate(kind: str | None, text: str) -> Validation:
    if not text.strip():
        return Validation(False, "non_empty", "model returned nothing", text)

    if kind in CODE_KINDS:
        code = extract_code(text)
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return Validation(False, "python_syntax", f"line {exc.lineno}: {exc.msg}", code)
        if kind == "unit_tests":
            tests = [
                n
                for n in ast.walk(tree)
                if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
                and n.name.startswith("test")
            ]
            if not tests:
                return Validation(False, "has_tests", "no test_ functions found", code)
            return Validation(True, "python_syntax+has_tests", f"{len(tests)} tests", code)
        return Validation(True, "python_syntax", "parses", code)

    if kind in JSON_KINDS:
        body = extract_code(text)
        try:
            json.loads(body)
        except json.JSONDecodeError:
            return Validation(True, "non_empty", "non-JSON conversion target", body)
        return Validation(True, "json_parse", "parses", body)

    return Validation(True, "non_empty", f"{len(text)} characters", text.strip())
