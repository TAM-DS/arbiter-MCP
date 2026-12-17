"""Complexity classifier: explainable rules, no model call.

Every decision carries the reasons that produced it, so a person can disagree with a
specific rule instead of arguing with a score.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import gate
from .savings import estimate_tokens, handoff_tokens

LOW, MEDIUM, HIGH = "LOW", "MEDIUM", "HIGH"
_ORDER = [LOW, MEDIUM, HIGH]

# Kinds a host agent may pass explicitly. Each has a starting level.
KINDS: dict[str, str] = {
    "unit_tests": LOW,
    "docstring": LOW,
    "comments": LOW,
    "rename": LOW,
    "format": LOW,
    "type_hints": LOW,
    "commit_message": LOW,
    "convert": LOW,
    "regex": MEDIUM,
    "summarize": MEDIUM,
    "boilerplate": MEDIUM,
    "sql": MEDIUM,
    "refactor": HIGH,
    "debug": HIGH,
    "design": HIGH,
    "review": HIGH,
}

# Keyword signals read from the task description when no kind is given.
_LOW_WORDS = re.compile(
    r"\b(unit tests?|pytest|docstrings?|comments?|rename|reformat|format|type hints?|"
    r"commit message|convert|yaml|csv to json|json to yaml|boilerplate|scaffold|stub)\b",
    re.I,
)
_HIGH_WORDS = re.compile(
    r"\b(architect\w*|design|security|threat model|vulnerab\w*|concurren\w*|race condition|"
    r"(?:partition(?:ing)?|sharding) strateg(?:y|ies)|deadlock|distributed|"
    r"migrat\w*|root cause|debug\w*|performance|optimi[sz]e|"
    r"across (?:the )?(?:codebase|modules|services)|auth\w*|cryptograph\w*|trade-?offs?)\b",
    re.I,
)

# Kind inferred from the wording, used to pick validation when the host passes none.
# It never changes the complexity level, which is decided above.
_KIND_HINTS: list[tuple[str, re.Pattern[str]]] = [
    ("unit_tests", re.compile(r"\b(unit tests?|pytest)\b", re.I)),
    ("docstring", re.compile(r"\bdocstrings?\b", re.I)),
    ("type_hints", re.compile(r"\btype hints?\b", re.I)),
    ("rename", re.compile(r"\brename\b", re.I)),
    ("format", re.compile(r"\b(reformat|pep ?8)\b", re.I)),
    ("comments", re.compile(r"\bcomments?\b", re.I)),
    ("commit_message", re.compile(r"\bcommit message\b", re.I)),
    ("convert", re.compile(r"\bconvert\b", re.I)),
]


def infer_kind(task: str) -> str | None:
    for kind, pattern in _KIND_HINTS:
        if pattern.search(task):
            return kind
    return None


# A 7B local model has a small working context. Big payloads go up a level.
LARGE_PAYLOAD_TOKENS = 6000


@dataclass
class Classification:
    level: str
    reasons: list[str] = field(default_factory=list)
    kind: str | None = None
    payload_tokens: int = 0
    inferred_kind: str | None = None

    @property
    def effective_kind(self) -> str | None:
        return self.kind or self.inferred_kind

    def to_dict(self) -> dict[str, object]:
        return {
            "level": self.level,
            "reasons": self.reasons,
            "kind": self.kind,
            "payload_tokens": self.payload_tokens,
            "inferred_kind": self.inferred_kind,
        }


def _bump(level: str) -> str:
    return _ORDER[min(_ORDER.index(level) + 1, len(_ORDER) - 1)]


def classify(task: str, payload: str = "", kind: str | None = None) -> Classification:
    return _classify(task, estimate_tokens(payload), kind)


def _classify(task: str, tokens: int, kind: str | None) -> Classification:
    reasons: list[str] = []

    if kind is not None:
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}; expected one of {sorted(KINDS)}")
        level = KINDS[kind]
        reasons.append(f"kind '{kind}' starts at {level}")
    else:
        high = _HIGH_WORDS.findall(task)
        low = _LOW_WORDS.findall(task)
        if high:
            level = HIGH
            reasons.append(f"task mentions {', '.join(sorted({h.lower() for h in high}))}")
        elif low:
            level = LOW
            reasons.append(f"task mentions {', '.join(sorted({w.lower() for w in low}))}")
        else:
            level = MEDIUM
            reasons.append("no clear signal in the task; defaulting to MEDIUM")

    if kind is not None and level != HIGH and _HIGH_WORDS.search(task):
        level = HIGH
        reasons.append("task text raises a high-complexity signal")

    if tokens > LARGE_PAYLOAD_TOKENS and level != HIGH:
        level = _bump(level)
        reasons.append(f"payload ~{tokens} tokens exceeds {LARGE_PAYLOAD_TOKENS}")

    inferred = None if kind is not None else infer_kind(task)
    return Classification(
        level=level, reasons=reasons, kind=kind, payload_tokens=tokens, inferred_kind=inferred
    )


def length_only_baseline(task: str, payload: str = "") -> str:
    """The naive router Arbiter is measured against: size decides everything."""
    tokens = estimate_tokens(task + payload)
    if tokens < 300:
        return LOW
    if tokens < 1500:
        return MEDIUM
    return HIGH


def preview(
    task: str,
    payload: str = "",
    kind: str | None = None,
    *,
    payload_ref: str | None = None,
    payload_chars: int | None = None,
    expected_output_tokens: int | None = None,
) -> dict[str, object]:
    """Estimate a future route call. A size-only preview has no payload to scan."""
    if payload_chars is not None:
        if payload or payload_ref is not None or payload_chars < 0:
            raise ValueError("use nonnegative payload_chars instead of a payload or reference")
        tokens = (payload_chars + 3) // 4
        handoff = estimate_tokens(task) + tokens
    else:
        tokens = estimate_tokens(payload)
        handoff = handoff_tokens(task, payload, payload_ref=payload_ref)
    cls = _classify(task, tokens, kind)
    findings = gate.scan(f"{task}\n{payload}")
    net = None
    if expected_output_tokens is not None:
        if expected_output_tokens < 0:
            raise ValueError("expected_output_tokens must be nonnegative")
        net = expected_output_tokens - handoff
    if cls.level == HIGH:
        advice = "keep_with_host"
    elif net is not None and net <= 0:
        advice = "shorten_handoff_or_keep_with_host"
    else:
        advice = "eligible_for_local_attempt"
    return {
        "complexity": cls.to_dict(),
        "sensitivity": "unknown"
        if payload_chars is not None and not findings
        else gate.sensitivity(findings),
        "findings": [f.to_dict() for f in findings],
        "payload_scanned": payload_chars is None,
        "handoff_tokens": handoff,
        "min_output_tokens_for_positive_net": handoff + 1,
        "net_output_tokens_if_accepted": net if cls.level != HIGH else None,
        "advice": advice,
    }
