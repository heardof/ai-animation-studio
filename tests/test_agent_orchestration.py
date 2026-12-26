"""Unit tests for studio.agent_orchestration (Phase 9 V2-0901..V2-0914)."""

from __future__ import annotations

import unittest

from studio.agent_orchestration import (
    POLICY_AI_VIDEO,
    AgentSpec,
    DagNode,
    MemoryRecord,
    ModelRouteCandidate,
    ProjectMemoryStore,
    assert_role_isolation,
    route_model,
    schedule_dag,
    summarize_execution_costs,
)


class AgentOrchestrationTests(unittest.TestCase):
    def test_dag_waves_and_cycle_detection(self) -> None:
        waves = schedule_dag(
            [
                DagNode("brief", "director"),
                DagNode("script", "writer", ("brief",)),
                DagNode("rev_story", "critic_1", ("script",)),
                DagNode("rev_anim", "critic_2", ("script",)),
                DagNode("gate", "qa", ("rev_story", "rev_anim")),
            ]
        )
        self.assertEqual(waves, [["brief"], ["script"], ["rev_anim", "rev_story"], ["gate"]])
        with self.assertRaises(ValueError):
            schedule_dag([DagNode("a", "x", ("b",)), DagNode("b", "y", ("a",))])

    def test_role_isolation_and_model_routing(self) -> None:
        c1 = AgentSpec("writer", "creator", ("write",))
        c2 = AgentSpec("writer2", "creator", ("write",))
        r1 = AgentSpec("critic", "reviewer", ("review",))
        assert_role_isolation(c1, r1)
        with self.assertRaises(ValueError):
            assert_role_isolation(c1, c2)

        chosen = route_model(
            [
                ModelRouteCandidate("p1", "big", 9.5, 2.0, 900, "public", healthy=False),
                ModelRouteCandidate("p2", "local_m", 8.0, 0.1, 400, "local", healthy=True),
                ModelRouteCandidate("p3", "fast_m", 7.5, 0.5, 150, "enterprise", healthy=True),
            ],
            priority="privacy",
            require_local=True,
        )
        self.assertEqual(chosen.model_id, "local_m")

    def test_memory_protection_and_cost_accounting(self) -> None:
        store = ProjectMemoryStore()
        store.put(MemoryRecord("m1", "style", 2, "Warm daylight", "brief_v2", approved=True, locked=True))
        with self.assertRaises(PermissionError):
            store.put(MemoryRecord("m1", "style", 3, "Dark neon", "old_note"))
        with self.assertRaises(PermissionError):
            store.delete("m1")

        costs = summarize_execution_costs(
            [
                {"kind": "token", "cost_usd": 0.25},
                {"kind": "static_image", "cost_usd": 0.40},
                {"kind": "audio", "cost_usd": 0.15},
            ]
        )
        self.assertEqual(costs["total_cost_usd"], 0.8)
        self.assertEqual(costs["ai_video_generation"], POLICY_AI_VIDEO)

        with self.assertRaises(ValueError):
            summarize_execution_costs([{"kind": "ai_video", "cost_usd": 1.0}])


if __name__ == "__main__":
    unittest.main()
