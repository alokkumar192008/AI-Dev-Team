#!/usr/bin/env python3
"""Provider-neutral, fail-closed orchestration primitives."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
import threading
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Protocol

ALLOWED_REPOSITORIES = frozenset({"alokkumar192008/AI-Dev-Team"})
MAX_RETRIES = 2
SECRET_PATTERNS = (
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{24,}\b"),
)
PATH_PATTERN = re.compile(r"[A-Za-z0-9_.@+-]+(?:/[A-Za-z0-9_.@+-]+)*")


class Availability(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    QUOTA_EXHAUSTED = "quota_exhausted"
    UNKNOWN = "unknown"


class TaskState(str, Enum):
    QUEUED = "queued"
    DISPATCHED = "dispatched"
    WORKING = "working"
    REVIEW = "review"
    REMEDIATION = "remediation"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    MANUAL_REQUIRED = "manual_required"
    CANCELLED = "cancelled"


class ReconciliationOutcome(str, Enum):
    STARTED = "started"
    NOT_STARTED = "not_started"


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, retry_safe: bool = False) -> None:
        super().__init__(message)
        self.retry_safe = retry_safe


class ProviderUnavailable(ProviderError):
    pass


class ProviderQuotaExhausted(ProviderError):
    pass


@dataclass(frozen=True)
class TaskRequest:
    request_id: str
    repository: str
    idea: str
    allowed_paths: tuple[str, ...]
    acceptance_criteria: tuple[str, ...]
    out_of_scope: tuple[str, ...]
    risk: str
    no_spend: bool

    @classmethod
    def from_mapping(cls, data: Any) -> "TaskRequest":
        if not isinstance(data, dict):
            raise ValueError("Intake must be a JSON object.")
        expected = {
            "request_id", "repository", "idea", "allowed_paths",
            "acceptance_criteria", "out_of_scope", "risk", "no_spend",
        }
        if set(data) != expected:
            raise ValueError("Intake must contain exactly the documented fields.")
        if not isinstance(data["request_id"], str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", data["request_id"]
        ):
            raise ValueError("Invalid request_id.")
        if not isinstance(data["repository"], str) or data["repository"] not in ALLOWED_REPOSITORIES:
            raise ValueError("Target repository is not allowlisted.")
        if not isinstance(data["idea"], str) or not data["idea"].strip() or len(data["idea"]) > 4000:
            raise ValueError("Idea must contain 1 to 4,000 characters.")
        if not isinstance(data["risk"], str) or data["risk"] not in {"low", "medium"}:
            raise ValueError("Risk must be low or medium; high risk requires human approval.")
        if data["no_spend"] is not True:
            raise ValueError("The no-spend policy must be explicitly accepted.")

        paths = _string_list(data["allowed_paths"], "allowed_paths")
        criteria = _string_list(data["acceptance_criteria"], "acceptance_criteria")
        out_of_scope = _string_list(data["out_of_scope"], "out_of_scope")
        if not paths or not criteria or not out_of_scope:
            raise ValueError("Allowed paths, acceptance criteria, and out-of-scope items are required.")
        if any(not PATH_PATTERN.fullmatch(path) or any(
            part in {"", ".", ".."} for part in path.split("/")
        ) for path in paths):
            raise ValueError("Allowed paths must be safe repository-relative paths.")
        all_text = "\n".join((data["request_id"], data["repository"], data["idea"], *paths, *criteria, *out_of_scope))
        if any(pattern.search(all_text) for pattern in SECRET_PATTERNS):
            raise ValueError("Possible credential detected; remove and revoke it before resubmitting.")

        return cls(
            request_id=data["request_id"],
            repository=data["repository"],
            idea=data["idea"].strip(),
            allowed_paths=tuple(paths),
            acceptance_criteria=tuple(criteria),
            out_of_scope=tuple(out_of_scope),
            risk=data["risk"],
            no_spend=True,
        )

    def fingerprint(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _string_list(value: Any, name: str) -> list[str]:
    if (
        not isinstance(value, list)
        or len(value) > 50
        or any(not isinstance(item, str) or not item.strip() or len(item) > 500 for item in value)
    ):
        raise ValueError(f"{name} must be a list of 1 to 50 non-empty strings (maximum 500 characters each).")
    return [item.strip() for item in value]


@dataclass(frozen=True)
class ProviderCapability:
    provider: str
    availability: Availability
    dispatch_supported: bool
    verified: bool
    manual_only: bool = False
    idempotent_dispatch: bool = False
    evidence: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.provider, str) or not re.fullmatch(
            r"[a-z][a-z0-9_-]{0,63}", self.provider
        ):
            raise ValueError("Provider identity must be a lowercase identifier.")
        if not isinstance(self.availability, Availability):
            raise ValueError("Provider availability must use the normalized enum.")
        if any(
            not isinstance(value, bool)
            for value in (
                self.dispatch_supported,
                self.verified,
                self.manual_only,
                self.idempotent_dispatch,
            )
        ):
            raise ValueError("Provider capability flags must be booleans.")
        if not isinstance(self.evidence, str) or len(self.evidence) > 2000:
            raise ValueError("Provider evidence must be a bounded string.")

    @property
    def dispatchable(self) -> bool:
        return (
            self.availability is Availability.AVAILABLE
            and self.dispatch_supported
            and self.verified
            and not self.manual_only
        )


@dataclass(frozen=True)
class DispatchReceipt:
    provider_task_id: str
    evidence: str


class ProviderAdapter(Protocol):
    """Contract implemented by provider-specific adapters."""

    def capabilities(self, task: TaskRequest) -> ProviderCapability: ...

    def dispatch(self, task: TaskRequest, idempotency_key: str) -> DispatchReceipt: ...

    def status(self, provider_task_id: str) -> TaskState: ...

    def cancel(self, provider_task_id: str) -> bool: ...

    def result(self, provider_task_id: str) -> dict[str, str]: ...


class AntigravityManualAdapter:
    """Expose Antigravity as a manual hand-off, never as a running session."""

    def capabilities(self, task: TaskRequest) -> ProviderCapability:
        return ProviderCapability(
            provider="antigravity",
            availability=Availability.AVAILABLE,
            dispatch_supported=False,
            verified=True,
            manual_only=True,
            evidence="Use Actions → Prepare agent task; then launch the session manually.",
        )

    def dispatch(self, task: TaskRequest, idempotency_key: str) -> DispatchReceipt:
        raise ProviderUnavailable("Antigravity has no verified programmatic launch interface.")

    def status(self, provider_task_id: str) -> TaskState:
        raise ProviderUnavailable("Antigravity session status is externally operated.")

    def cancel(self, provider_task_id: str) -> bool:
        return False

    def result(self, provider_task_id: str) -> dict[str, str]:
        raise ProviderUnavailable("Antigravity results are handed off through a GitHub pull request.")


class CopilotUnconfiguredAdapter:
    """Fail closed until account and repository dispatch capability is verified."""

    def capabilities(self, task: TaskRequest) -> ProviderCapability:
        return ProviderCapability(
            provider="copilot",
            availability=Availability.UNKNOWN,
            dispatch_supported=False,
            verified=False,
            evidence="Account/repository enablement and secure user-token dispatch are unverified.",
        )

    def dispatch(self, task: TaskRequest, idempotency_key: str) -> DispatchReceipt:
        raise ProviderUnavailable("Copilot dispatch capability has not been verified.")

    def status(self, provider_task_id: str) -> TaskState:
        raise ProviderUnavailable("Copilot has not been configured.")

    def cancel(self, provider_task_id: str) -> bool:
        return False

    def result(self, provider_task_id: str) -> dict[str, str]:
        raise ProviderUnavailable("Copilot has not been configured.")


@dataclass
class TaskRecord:
    request_id: str
    repository: str
    fingerprint: str
    state: TaskState
    provider: str | None = None
    provider_task_id: str | None = None
    attempts: int = 0
    error_code: str | None = None
    evidence: list[str] = field(default_factory=list)
    active_writer: bool = False
    retry_safe: bool = False
    history: list[str] = field(default_factory=lambda: [TaskState.QUEUED.value])

    def audit_record(self) -> dict[str, Any]:
        """Return a prompt-free record suitable for a GitHub issue comment."""
        return {
            "request_id": self.request_id,
            "repository": self.repository,
            "fingerprint": self.fingerprint,
            "state": self.state.value,
            "provider": self.provider,
            "provider_task_id": _redact(self.provider_task_id) if self.provider_task_id else None,
            "attempts": self.attempts,
            "error_code": self.error_code,
            "evidence": list(self.evidence),
            "history": list(self.history),
            "active_writer": self.active_writer,
        }


class Coordinator:
    """Select only verified, available providers and serialize active writers."""

    def __init__(self, adapters: list[ProviderAdapter], max_retries: int = 0) -> None:
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or not 0 <= max_retries <= MAX_RETRIES:
            raise ValueError(f"max_retries must be between 0 and {MAX_RETRIES}.")
        self.adapters = tuple(adapters)
        self.max_attempts = max_retries + 1
        self._records: dict[str, TaskRecord] = {}
        self._tasks: dict[str, TaskRequest] = {}
        self._provider_adapters: dict[str, ProviderAdapter] = {}
        self._lock = threading.RLock()

    def dispatch(self, task: TaskRequest) -> TaskRecord:
        with self._lock:
            task = TaskRequest.from_mapping({
                **asdict(task),
                "allowed_paths": list(task.allowed_paths),
                "acceptance_criteria": list(task.acceptance_criteria),
                "out_of_scope": list(task.out_of_scope),
            })
            return copy.deepcopy(self._dispatch(task, retry=False))

    def _dispatch(self, task: TaskRequest, *, retry: bool) -> TaskRecord:
        fingerprint = task.fingerprint()
        existing = self._records.get(task.request_id)
        if existing:
            if existing.fingerprint != fingerprint:
                raise ValueError("request_id already belongs to a different task.")
            if not retry:
                if existing.state is not TaskState.QUEUED:
                    return existing
                record = existing
            else:
                if existing.state is not TaskState.BLOCKED or existing.attempts >= self.max_attempts:
                    raise ValueError("Task is not eligible for another bounded retry.")
                if any(item.active_writer for item in self._records.values() if item is not existing):
                    raise ValueError("Another task currently owns the writer slot.")
                if not existing.retry_safe:
                    raise ValueError("Provider did not confirm that retry is safe.")
                adapter = self._provider_adapters.get(existing.provider or "")
                if adapter is None:
                    raise ValueError("The provider for this task is no longer configured.")
                try:
                    capability = adapter.capabilities(task)
                except Exception:
                    raise ValueError("Provider capability could not be reverified.") from None
                if not capability.dispatchable or not capability.idempotent_dispatch:
                    raise ValueError("Retry requires a verified, idempotent provider dispatch.")
                return self._send(task, existing, adapter, capability)
        else:
            record = TaskRecord(
                request_id=task.request_id,
                repository=task.repository,
                fingerprint=fingerprint,
                state=TaskState.QUEUED,
            )
            self._records[task.request_id] = record
            self._tasks[task.request_id] = task

        if any(item.active_writer for item in self._records.values() if item is not record):
            record.state = TaskState.QUEUED
            record.error_code = "writer_busy"
            return record

        record.error_code = None
        candidates: list[tuple[ProviderAdapter, ProviderCapability]] = []
        for adapter in self.adapters:
            try:
                capability = adapter.capabilities(task)
            except Exception:
                continue
            if not isinstance(capability, ProviderCapability):
                continue
            if capability.dispatchable:
                self._provider_adapters[capability.provider] = adapter
                candidates.append((adapter, capability))
        if not candidates:
            record.state = TaskState.MANUAL_REQUIRED
            record.error_code = "no_verified_provider"
            manual = None
            for adapter in self.adapters:
                try:
                    capability = adapter.capabilities(task)
                except Exception:
                    continue
                if isinstance(capability, ProviderCapability) and capability.manual_only:
                    manual = capability
                    break
            if manual:
                record.provider = manual.provider
                record.evidence.append(_redact(manual.evidence))
            else:
                record.evidence.append("No verified automatic provider is available; manual launch is required.")
            record.history.append(record.state.value)
            return record
        adapter, capability = candidates[0]
        record.provider = capability.provider
        return self._send(task, record, adapter, capability)

    def _send(
        self,
        task: TaskRequest,
        record: TaskRecord,
        adapter: ProviderAdapter,
        capability: ProviderCapability,
    ) -> TaskRecord:
        record.provider = capability.provider
        if capability.evidence:
            record.evidence.append(_redact(capability.evidence))
        record.attempts += 1
        record.active_writer = True
        record.retry_safe = False
        try:
            receipt = adapter.dispatch(task, task.request_id)
        except ProviderQuotaExhausted:
            record.active_writer = False
            record.state = TaskState.BLOCKED
            record.error_code = "quota_exhausted"
        except ProviderUnavailable as exc:
            record.state = TaskState.BLOCKED
            record.error_code = "provider_unavailable"
            record.retry_safe = exc.retry_safe and capability.idempotent_dispatch
            if record.retry_safe:
                record.active_writer = False
                record.evidence.append("Provider confirmed no task was started; a bounded retry is safe.")
            else:
                record.evidence.append("Dispatch outcome is uncertain; retain the writer lock and do not retry.")
        except Exception:
            record.state = TaskState.BLOCKED
            record.error_code = "provider_error"
            record.retry_safe = False
            record.evidence.append("Provider error details were omitted; retain the writer lock until reconciled.")
        else:
            if (
                not isinstance(receipt, DispatchReceipt)
                or not isinstance(receipt.provider_task_id, str)
                or not receipt.provider_task_id
                or len(receipt.provider_task_id) > 256
                or not isinstance(receipt.evidence, str)
                or len(receipt.evidence) > 2000
            ):
                record.state = TaskState.BLOCKED
                record.error_code = "invalid_provider_receipt"
                record.retry_safe = False
                record.evidence.append("Provider returned an invalid receipt; retain the writer lock until reconciled.")
            else:
                record.state = TaskState.DISPATCHED
                record.provider_task_id = receipt.provider_task_id
                record.evidence.append(_redact(receipt.evidence))
        record.history.append(record.state.value)
        return record

    def retry(self, request_id: str) -> TaskRecord:
        with self._lock:
            record = self._records.get(request_id)
            if record is None:
                raise ValueError("Unknown request_id.")
            return copy.deepcopy(self._dispatch(self._tasks[request_id], retry=True))

    def reconcile(
        self,
        request_id: str,
        outcome: ReconciliationOutcome,
        evidence: str,
        provider_task_id: str | None = None,
    ) -> TaskRecord:
        with self._lock:
            record = self._records.get(request_id)
            if record is None or record.state is not TaskState.BLOCKED or not record.active_writer:
                raise ValueError("Task has no uncertain dispatch to reconcile.")
            if not isinstance(outcome, ReconciliationOutcome):
                raise ValueError("Reconciliation outcome must be started or not_started.")
            if not isinstance(evidence, str) or not evidence.strip() or len(evidence) > 2000:
                raise ValueError("Reconciliation requires bounded evidence.")
            adapter = self._provider_adapters.get(record.provider or "")
            if adapter is None:
                raise ValueError("The provider for this task is no longer configured.")

            if outcome is ReconciliationOutcome.STARTED:
                if (
                    not isinstance(provider_task_id, str)
                    or not provider_task_id
                    or len(provider_task_id) > 256
                ):
                    raise ValueError("A valid provider task ID is required for a started task.")
                record.provider_task_id = provider_task_id
                record.state = TaskState.DISPATCHED
                record.active_writer = True
                record.retry_safe = False
                record.error_code = None
            else:
                if provider_task_id is not None:
                    raise ValueError("A provider task ID conflicts with a not_started outcome.")
                record.provider_task_id = None
                record.active_writer = False
                record.error_code = "provider_unavailable"
                try:
                    capability = adapter.capabilities(self._tasks[request_id])
                except Exception:
                    capability = None
                record.retry_safe = bool(
                    isinstance(capability, ProviderCapability)
                    and capability.dispatchable
                    and capability.idempotent_dispatch
                )

            record.evidence.append(_redact(evidence.strip()))
            record.history.append(record.state.value)
            return copy.deepcopy(record)

    def update_status(self, request_id: str) -> TaskRecord:
        with self._lock:
            record = self._records.get(request_id)
            if record is None or not record.provider_task_id:
                raise ValueError("Task has no provider session to poll.")
            adapter = self._provider_adapters.get(record.provider or "")
            if adapter is None:
                raise ValueError("The provider for this task is no longer configured.")
            try:
                next_state = adapter.status(record.provider_task_id)
            except Exception:
                raise ProviderUnavailable("Provider status could not be retrieved.") from None
            if not isinstance(next_state, TaskState):
                raise ValueError("Provider returned an invalid lifecycle state.")
            allowed = {
                TaskState.DISPATCHED: {TaskState.WORKING, TaskState.REVIEW, TaskState.BLOCKED, TaskState.CANCELLED},
                TaskState.WORKING: {TaskState.REVIEW, TaskState.BLOCKED, TaskState.CANCELLED},
                TaskState.REVIEW: {TaskState.REMEDIATION, TaskState.COMPLETED, TaskState.BLOCKED, TaskState.CANCELLED},
                TaskState.REMEDIATION: {TaskState.WORKING, TaskState.REVIEW, TaskState.BLOCKED, TaskState.CANCELLED},
            }
            if next_state not in allowed.get(record.state, set()):
                raise ValueError(f"Invalid lifecycle transition: {record.state.value} -> {next_state.value}.")
            record.state = next_state
            record.active_writer = next_state in {TaskState.DISPATCHED, TaskState.WORKING, TaskState.REMEDIATION}
            record.retry_safe = False
            record.history.append(record.state.value)
            return copy.deepcopy(record)

    def get_record(self, request_id: str) -> TaskRecord:
        with self._lock:
            record = self._records.get(request_id)
            if record is None:
                raise ValueError("Unknown request_id.")
            return copy.deepcopy(record)

    def cancel(self, request_id: str) -> bool:
        with self._lock:
            record = self._records.get(request_id)
            if record is None or not record.provider_task_id:
                raise ValueError("Task has no provider session to cancel.")
            if record.state not in {TaskState.DISPATCHED, TaskState.WORKING, TaskState.REVIEW, TaskState.REMEDIATION}:
                raise ValueError("Task cannot be cancelled from its current state.")
            adapter = self._provider_adapters.get(record.provider or "")
            if adapter is None:
                raise ValueError("The provider for this task is no longer configured.")
            try:
                cancelled = adapter.cancel(record.provider_task_id)
            except Exception:
                raise ProviderUnavailable("Provider cancellation could not be confirmed.") from None
            if not isinstance(cancelled, bool):
                raise ValueError("Provider returned an invalid cancellation result.")
            if not cancelled:
                return False
            record.state = TaskState.CANCELLED
            record.active_writer = False
            record.history.append(record.state.value)
            return True

    def result(self, request_id: str) -> dict[str, str]:
        with self._lock:
            record = self._records.get(request_id)
            if record is None or not record.provider_task_id:
                raise ValueError("Task has no provider result.")
            if record.state not in {TaskState.REVIEW, TaskState.COMPLETED}:
                raise ValueError("Provider result is not ready for hand-off.")
            adapter = self._provider_adapters.get(record.provider or "")
            if adapter is None:
                raise ValueError("The provider for this task is no longer configured.")
            try:
                raw_result = adapter.result(record.provider_task_id)
            except Exception:
                raise ProviderUnavailable("Provider result could not be retrieved.") from None
            if not isinstance(raw_result, dict) or any(
                not isinstance(key, str) or not isinstance(value, str)
                for key, value in raw_result.items()
            ):
                raise ValueError("Provider returned an invalid result.")
            pull_request_url = raw_result.get("pull_request_url")
            if pull_request_url is not None and not re.fullmatch(
                r"https://github\.com/alokkumar192008/AI-Dev-Team/pull/[1-9][0-9]*",
                pull_request_url,
            ):
                raise ValueError("Provider returned a pull request outside the allowlisted repository.")
            return {_redact(key): _redact(value) for key, value in raw_result.items()}


def main() -> int:
    try:
        task = TaskRequest.from_mapping(json.load(sys.stdin))
        coordinator = Coordinator([CopilotUnconfiguredAdapter(), AntigravityManualAdapter()])
        record = coordinator.dispatch(task)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"Task not dispatched: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(record.audit_record(), sort_keys=True))
    return 0


def _redact(value: str) -> str:
    for pattern in SECRET_PATTERNS:
        value = pattern.sub("[REDACTED]", value)
    return value[:2000]


if __name__ == "__main__":
    raise SystemExit(main())
