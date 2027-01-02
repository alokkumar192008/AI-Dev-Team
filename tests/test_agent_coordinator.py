"""Deterministic tests for provider-neutral orchestration."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from agent_coordinator import (
    AntigravityManualAdapter,
    Availability,
    Coordinator,
    CopilotUnconfiguredAdapter,
    DispatchReceipt,
    ProviderCapability,
    ProviderQuotaExhausted,
    ProviderUnavailable,
    ReconciliationOutcome,
    TaskRequest,
    TaskState,
)


REPOSITORY = "alokkumar192008/AI-Dev-Team"


def intake(request_id="task-1", **overrides):
    data = {
        "request_id": request_id,
        "repository": REPOSITORY,
        "idea": "Add a small feature with tests.",
        "allowed_paths": ["scripts/agent_coordinator.py", "tests/test_agent_coordinator.py"],
        "acceptance_criteria": ["The coordinator rejects unverified dispatch."],
        "out_of_scope": ["No changes to other repositories."],
        "risk": "low",
        "no_spend": True,
    }
    data.update(overrides)
    return TaskRequest.from_mapping(data)


class FakeAdapter:
    def __init__(self, *, capability=None, failures=(), statuses=(), cancel_result=True, result=None):
        self.capability = capability or ProviderCapability(
            provider="fake",
            availability=Availability.AVAILABLE,
            dispatch_supported=True,
            verified=True,
            idempotent_dispatch=True,
        )
        self.failures = list(failures)
        self.statuses = list(statuses)
        self.cancel_result = cancel_result
        self.output = result or {
            "summary": "Implemented",
            "pull_request_url": f"https://github.com/{REPOSITORY}/pull/2",
        }
        self.dispatch_calls = []
        self.cancel_calls = []

    def capabilities(self, task):
        return self.capability

    def dispatch(self, task, idempotency_key):
        self.dispatch_calls.append(idempotency_key)
        if self.failures:
            raise self.failures.pop(0)
        return DispatchReceipt("fake-task-1", "Started fake task.")

    def status(self, provider_task_id):
        return self.statuses.pop(0)

    def cancel(self, provider_task_id):
        self.cancel_calls.append(provider_task_id)
        return self.cancel_result

    def result(self, provider_task_id):
        return self.output


class TaskIntakeTests(unittest.TestCase):
    def test_accepts_normalized_task(self):
        task = intake()
        self.assertEqual(task.repository, REPOSITORY)
        self.assertEqual(task.risk, "low")

    def test_rejects_malformed_and_unknown_intake_fields(self):
        for data in (None, [], {"unknown": "field"}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                TaskRequest.from_mapping(data)

    def test_rejects_unsupported_repository_high_risk_and_spend(self):
        invalid = (
            {"repository": "owner/other"},
            {"risk": "high"},
            {"no_spend": False},
        )
        for change in invalid:
            with self.subTest(change=change), self.assertRaises(ValueError):
                intake(**change)

    def test_rejects_unsafe_paths_missing_criteria_and_secret_without_echo(self):
        for path in ("/etc/passwd", "../outside.py", "scripts/../private.py", "scripts\\file.py"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                intake(allowed_paths=[path])

        with self.assertRaises(ValueError):
            intake(acceptance_criteria=[])

        token = "ghp_" + "A" * 32
        with self.assertRaises(ValueError) as error:
            intake(idea=f"Please use {token}")
        self.assertNotIn(token, str(error.exception))


class CoordinatorTests(unittest.TestCase):
    def test_contract_capability_gate_fails_closed_and_manual_is_not_running(self):
        for capability in (
            ProviderCapability("fake", Availability.UNKNOWN, True, True),
            ProviderCapability("fake", Availability.QUOTA_EXHAUSTED, True, True),
            ProviderCapability("fake", Availability.AVAILABLE, True, False),
            ProviderCapability("fake", Availability.AVAILABLE, False, True),
        ):
            adapter = FakeAdapter(capability=capability)
            record = Coordinator([adapter]).dispatch(intake())
            self.assertEqual(record.state, TaskState.MANUAL_REQUIRED)
            self.assertEqual(adapter.dispatch_calls, [])
            self.assertIsNone(record.provider_task_id)

        record = Coordinator(
            [CopilotUnconfiguredAdapter(), AntigravityManualAdapter()]
        ).dispatch(intake())
        self.assertEqual(record.state, TaskState.MANUAL_REQUIRED)
        self.assertEqual(record.provider, "antigravity")
        self.assertIn("manually", record.evidence[0])
        self.assertIsNone(record.provider_task_id)
        self.assertEqual(record.history, ["queued", "manual_required"])

    def test_quota_failure_is_normalized_and_never_auto_retried(self):
        adapter = FakeAdapter(failures=[ProviderQuotaExhausted("quota exhausted")])
        coordinator = Coordinator([adapter], max_retries=2)
        record = coordinator.dispatch(intake())
        self.assertEqual(record.state, TaskState.BLOCKED)
        self.assertEqual(record.error_code, "quota_exhausted")
        self.assertEqual(record.attempts, 1)
        with self.assertRaises(ValueError):
            coordinator.retry(record.request_id)
        self.assertEqual(len(adapter.dispatch_calls), 1)

    def test_duplicate_request_is_idempotent_and_conflicting_reuse_is_rejected(self):
        adapter = FakeAdapter()
        coordinator = Coordinator([adapter])
        task = intake()
        first = coordinator.dispatch(task)
        second = coordinator.dispatch(task)
        self.assertEqual(first.state, second.state)
        self.assertEqual(adapter.dispatch_calls, ["task-1"])

        changed = intake(idea="A different task.")
        with self.assertRaisesRegex(ValueError, "different task"):
            coordinator.dispatch(changed)
        self.assertEqual(adapter.dispatch_calls, ["task-1"])

    def test_retry_is_explicit_safe_bounded_and_idempotent(self):
        adapter = FakeAdapter(
            failures=[ProviderUnavailable("No task created.", retry_safe=True)]
        )
        coordinator = Coordinator([adapter], max_retries=1)
        task = intake()
        record = coordinator.dispatch(task)
        self.assertEqual(record.error_code, "provider_unavailable")
        self.assertTrue(record.retry_safe)
        self.assertEqual(coordinator.retry(task.request_id).state, TaskState.DISPATCHED)
        self.assertEqual(adapter.dispatch_calls, ["task-1", "task-1"])
        with self.assertRaises(ValueError):
            coordinator.retry(task.request_id)

    def test_uncertain_dispatch_requires_reconciliation_before_retry(self):
        adapter = FakeAdapter(failures=[ProviderUnavailable("unknown outcome")])
        coordinator = Coordinator([adapter], max_retries=1)
        task = intake()
        record = coordinator.dispatch(task)
        self.assertFalse(record.retry_safe)
        self.assertTrue(record.active_writer)
        self.assertIn("uncertain", record.evidence[-1])
        with self.assertRaisesRegex(ValueError, "confirm"):
            coordinator.retry(record.request_id)
        blocked = coordinator.dispatch(intake("writer-after-uncertain"))
        self.assertEqual(blocked.state, TaskState.QUEUED)
        self.assertEqual(blocked.error_code, "writer_busy")
        self.assertEqual(adapter.dispatch_calls, ["task-1"])
        reconciled = coordinator.reconcile(
            task.request_id,
            ReconciliationOutcome.NOT_STARTED,
            "Provider confirmed no task was created.",
        )
        self.assertFalse(reconciled.active_writer)
        self.assertTrue(reconciled.retry_safe)
        self.assertEqual(coordinator.retry(task.request_id).state, TaskState.DISPATCHED)
        self.assertEqual(adapter.dispatch_calls, ["task-1", "task-1"])

    def test_uncertain_dispatch_can_be_reconciled_as_started(self):
        adapter = FakeAdapter(
            failures=[ProviderUnavailable("unknown outcome")],
            statuses=[TaskState.WORKING],
        )
        coordinator = Coordinator([adapter])
        record = coordinator.dispatch(intake())
        reconciled = coordinator.reconcile(
            record.request_id,
            ReconciliationOutcome.STARTED,
            "Provider confirmed task creation.",
            provider_task_id="confirmed-task-1",
        )
        self.assertEqual(reconciled.state, TaskState.DISPATCHED)
        self.assertEqual(
            coordinator.update_status(record.request_id).state,
            TaskState.WORKING,
        )

    def test_status_transitions_and_result_handoff_are_normalized(self):
        token = "ghp_" + "B" * 32
        adapter = FakeAdapter(
            statuses=[TaskState.WORKING, TaskState.REVIEW, TaskState.COMPLETED],
            result={
                "summary": f"Done {token}",
                "pull_request_url": f"https://github.com/{REPOSITORY}/pull/2",
            },
        )
        coordinator = Coordinator([adapter])
        record = coordinator.dispatch(intake())
        self.assertTrue(record.active_writer)
        self.assertEqual(coordinator.update_status(record.request_id).state, TaskState.WORKING)
        self.assertEqual(coordinator.update_status(record.request_id).state, TaskState.REVIEW)
        self.assertFalse(coordinator.get_record(record.request_id).active_writer)
        self.assertNotIn(token, coordinator.result(record.request_id)["summary"])
        self.assertEqual(coordinator.update_status(record.request_id).state, TaskState.COMPLETED)
        self.assertEqual(
            coordinator.get_record(record.request_id).history,
            ["queued", "dispatched", "working", "review", "completed"],
        )

    def test_invalid_lifecycle_transition_is_rejected(self):
        adapter = FakeAdapter(statuses=[TaskState.QUEUED])
        coordinator = Coordinator([adapter])
        record = coordinator.dispatch(intake())
        with self.assertRaisesRegex(ValueError, "Invalid lifecycle transition"):
            coordinator.update_status(record.request_id)

    def test_provider_cannot_skip_review_before_completion(self):
        adapter = FakeAdapter(statuses=[TaskState.COMPLETED])
        coordinator = Coordinator([adapter])
        record = coordinator.dispatch(intake())
        with self.assertRaisesRegex(ValueError, "Invalid lifecycle transition"):
            coordinator.update_status(record.request_id)
        self.assertEqual(coordinator.get_record(record.request_id).state, TaskState.DISPATCHED)
        with self.assertRaisesRegex(ValueError, "not ready"):
            coordinator.result(record.request_id)

    def test_result_rejects_pull_request_outside_allowlist(self):
        adapter = FakeAdapter(
            statuses=[TaskState.REVIEW],
            result={"pull_request_url": "https://github.com/other/repo/pull/2"},
        )
        coordinator = Coordinator([adapter])
        record = coordinator.dispatch(intake())
        coordinator.update_status(record.request_id)
        with self.assertRaisesRegex(ValueError, "outside the allowlisted repository"):
            coordinator.result(record.request_id)

    def test_writer_slot_serializes_dispatches(self):
        adapter = FakeAdapter(statuses=[TaskState.REVIEW])
        coordinator = Coordinator([adapter])
        first = coordinator.dispatch(intake("writer-1"))
        second_task = intake("writer-2")
        second = coordinator.dispatch(second_task)
        self.assertEqual(first.state, TaskState.DISPATCHED)
        self.assertEqual(second.state, TaskState.QUEUED)
        self.assertEqual(second.error_code, "writer_busy")
        self.assertEqual(adapter.dispatch_calls, ["writer-1"])
        self.assertFalse(coordinator.update_status(first.request_id).active_writer)
        self.assertEqual(coordinator.dispatch(second_task).state, TaskState.DISPATCHED)
        self.assertEqual(adapter.dispatch_calls, ["writer-1", "writer-2"])

    def test_mutating_returned_snapshot_cannot_release_writer_lock(self):
        adapter = FakeAdapter()
        coordinator = Coordinator([adapter])
        snapshot = coordinator.dispatch(intake("locked"))
        snapshot.active_writer = False
        snapshot.state = TaskState.COMPLETED
        self.assertEqual(coordinator.get_record("locked").state, TaskState.DISPATCHED)
        blocked = coordinator.dispatch(intake("still-locked"))
        self.assertEqual(blocked.error_code, "writer_busy")
        self.assertEqual(adapter.dispatch_calls, ["locked"])

    def test_cancel_is_supported_only_for_active_tasks(self):
        adapter = FakeAdapter()
        coordinator = Coordinator([adapter])
        record = coordinator.dispatch(intake())
        self.assertTrue(coordinator.cancel(record.request_id))
        cancelled = coordinator.get_record(record.request_id)
        self.assertEqual(cancelled.state, TaskState.CANCELLED)
        self.assertFalse(cancelled.active_writer)
        self.assertEqual(adapter.cancel_calls, ["fake-task-1"])

    def test_audit_record_is_prompt_free_and_secret_redacted(self):
        token = "ghp_" + "C" * 32
        adapter = FakeAdapter(statuses=[TaskState.REVIEW], result={"note": token})
        coordinator = Coordinator([adapter])
        record = coordinator.dispatch(intake(idea="Do not copy this prompt to GitHub."))
        serialized = str(record.audit_record())
        self.assertNotIn("Do not copy this prompt", serialized)
        coordinator.update_status(record.request_id)
        self.assertNotIn(token, str(coordinator.result(record.request_id)))


if __name__ == "__main__":
    unittest.main()
