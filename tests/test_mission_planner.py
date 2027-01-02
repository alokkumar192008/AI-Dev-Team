"""Tests for safe, dependency-aware mission fan-out."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mission_planner import build_mission_plan

def task(tid, **change):
    item = {"task_id": tid, "title": f"Build {tid}", "provider": "antigravity", "agent_name": "Worker", "role": "implementer", "depends_on": [], "allowed_paths": [f"src/{tid}.py"], "acceptance_criteria": ["The task is tested."], "out_of_scope": ["Do not change unrelated modules."], "instructions": "Implement only the assigned task.", "risk": "low"}
    item.update(change)
    return item

def mission(tasks=None, **change):
    data = {"mission_id": "demo-mission", "repository": "owner/project", "goal": "Deliver a bounded feature.", "no_spend": True, "tasks": tasks if tasks is not None else [task("one")]}
    data.update(change)
    return data

class MissionPlannerTests(unittest.TestCase):
    def test_stable_packets_and_unique_branches(self):
        data = mission([task("ui", allowed_paths=["ui/board.py"]), task("api", allowed_paths=["api/routes.py"])])
        plan = build_mission_plan(data)
        self.assertEqual(plan, build_mission_plan(data))
        self.assertEqual(plan["task_order"], ["ui", "api"])
        self.assertEqual(plan["tasks"][0]["branch"], "agent/demo-mission/ui-implementer")
        self.assertNotEqual(plan["tasks"][0]["request_id"], plan["tasks"][1]["request_id"])

    def test_dependency_order(self):
        plan = build_mission_plan(mission([task("final", depends_on=["base"]), task("other"), task("base")]))
        self.assertEqual(plan["task_order"], ["other", "base", "final"])
        self.assertIn("approved and merged", plan["tasks"][-1]["issue_body"])

    def test_rejects_duplicate_ids_missing_self_and_cyclic_dependencies(self):
        cases = [[task("a"), task("a", allowed_paths=["x.py"])], [task("a", depends_on=["missing"])], [task("a", depends_on=["a"])], [task("a", depends_on=["b"]), task("b", depends_on=["a"], allowed_paths=["b.py"])]]
        for items in cases:
            with self.subTest(items=items), self.assertRaises(ValueError):
                build_mission_plan(mission(items))

    def test_rejects_exact_parent_child_and_casefolded_write_collisions(self):
        cases = [[task("a", allowed_paths=["src/shared.py"]), task("b", allowed_paths=["src/shared.py"])], [task("a", allowed_paths=["src"]), task("b", allowed_paths=["src/private/file.py"])], [task("a", allowed_paths=["Src/App.py"]), task("b", allowed_paths=["src/app.py"])]]
        for items in cases:
            with self.subTest(items=items), self.assertRaisesRegex(ValueError, "overlaps"):
                build_mission_plan(mission(items))

    def test_architect_is_read_only_and_has_no_branch(self):
        plan = build_mission_plan(mission([
            task("design", role="architect", provider="chatgpt", allowed_paths=["src/app.py"])
        ]))
        architect = plan["tasks"][0]
        self.assertIsNone(architect["branch"])
        self.assertIsNone(architect["base_ref"])
        self.assertIn("read-only", architect["issue_body"])

    def test_dependency_start_conditions_account_for_read_only_roles(self):
        writer_plan = build_mission_plan(mission([
            task("design", role="architect", provider="chatgpt", allowed_paths=["docs/design.md"]),
            task("build", depends_on=["design"]),
        ]))
        build_body = writer_plan["tasks"][1]["issue_body"]
        self.assertIn("approved and merged into main", build_body)
        self.assertIn("every read-only dependency issue is closed", build_body)

        review_plan = build_mission_plan(mission([
            task("build", allowed_paths=["src/build.py"]),
            task("review", role="reviewer", provider="chatgpt", depends_on=["build"],
                 allowed_paths=["src/build.py"]),
        ]))
        review_body = review_plan["tasks"][1]["issue_body"]
        self.assertIn("non-draft and ready for review", review_body)
        self.assertIn("every read-only dependency issue is closed", review_body)

    def test_reviewer_is_read_only_and_can_inspect_owned_paths(self):
        plan = build_mission_plan(mission([task("build", allowed_paths=["src/app.py"]), task("review", role="reviewer", provider="chatgpt", depends_on=["build"], allowed_paths=["src/app.py"])]))
        review = plan["tasks"][1]
        self.assertIsNone(review["branch"])
        self.assertIsNone(review["base_ref"])
        self.assertIn("read-only", review["issue_body"])

    def test_rejects_unsafe_paths(self):
        for path in ("../outside.py", "/etc/passwd", "src/../x.py", "src/.git/config", "src\\file.py"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "unsafe"):
                build_mission_plan(mission([task("a", allowed_paths=[path])]))

    def test_rejects_secret_without_echo(self):
        token = "ghp_" + "A" * 32
        with self.assertRaises(ValueError) as error:
            build_mission_plan(mission([task("a", instructions=f"Use {token}")]))
        self.assertNotIn(token, str(error.exception))

    def test_rejects_bad_risk_role_repository_spend_and_task_limit(self):
        for change in ({"no_spend": False}, {"mission_id": "Bad Space"}, {"repository": "owner/../other"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                build_mission_plan(mission(**change))
        with self.assertRaises(ValueError):
            build_mission_plan(mission([task(f"task-{i}") for i in range(13)]))
        with self.assertRaises(ValueError):
            build_mission_plan(mission([task("bad", role="owner")]))

    def test_does_not_claim_issue_creation_or_launch(self):
        plan = build_mission_plan(mission())
        self.assertIn("no agent was launched", plan["dispatch_note"])
        self.assertIn("Product Owner makes the final merge decision", plan["tasks"][0]["issue_body"])

if __name__ == "__main__":
    unittest.main()
