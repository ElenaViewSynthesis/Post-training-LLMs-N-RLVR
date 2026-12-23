import json

import pytest

from rsi_upstream.agent.llm import ScriptedClient
from rsi_upstream.forest import SPACES, Forest, ForestConfig, HeuristicPolicy, LLMResearchPolicy, SharedMemory
from rsi_upstream.forest.evaluators import PoolEvaluator
from rsi_upstream.schema import Trajectory
from rsi_upstream.meta import MetaTaskSpec, build_meta_task, build_research_traces, gap_closed, split_family
from rsi_upstream.schema import Provenance, TaskBundle


class FakeEvaluator:
    """Utility peaks when off_by_one is upweighted and k is large; screen fails for tiny max_f2p."""

    def screen(self, cfg):
        return {"ok": cfg["max_f2p"] >= 3, "yield": 0.6}

    def evaluate(self, cfg):
        u = 0.2 + 0.05 * cfg["mutator_weights"]["off_by_one"] + 0.01 * cfg["k"]
        return {"utility": min(u, 0.95), "metrics": {"tasks": 100}, "diagnosis": "agents stop before verifying"}


def test_forest_heuristic_runs_and_shares_memory(tmp_path):
    space = SPACES["swe"]
    mem = SharedMemory(tmp_path / "memory")
    best = Forest(space, FakeEvaluator(), lambda wid: HeuristicPolicy(space, seed=hash(wid) % 100), mem,
                  ForestConfig(workers=3, nodes_per_worker=4)).run()
    nodes = mem.nodes()
    assert len(nodes) == 12 and {n.worker for n in nodes} == {"agent1", "agent2", "agent3"}
    assert best is not None and best.utility == max(n.utility for n in nodes if n.utility is not None)
    assert len(mem.lessons(100)) == 12 and mem.leaderboard(1)[0]["node_id"] == best.node_id


def test_llm_policy_traces_become_research_trajectories(tmp_path):
    space = SPACES["swe"]
    mem = SharedMemory(tmp_path / "memory")
    replies = [json.dumps({"parent": None, "changes": {"mutator_weights": {"off_by_one": 3.0}, "k": 8},
                           "hypothesis": "more off-by-one bugs teach boundary checks"}),
               json.dumps({"decision": "deepen", "attribution": "off_by_one weight", "rule": "boundary bugs help"})]

    def factory(wid):
        return LLMResearchPolicy(ScriptedClient(replies * 3), space, tmp_path / "traces" / f"{wid}.jsonl")

    Forest(space, FakeEvaluator(), factory, mem, ForestConfig(workers=1, nodes_per_worker=2)).run()
    pos, neg = build_research_traces(tmp_path, lambda cfg: FakeEvaluator().evaluate(cfg)["utility"],
                                     baseline_config=space.default())
    assert len(pos) == 1 and not neg
    msgs = pos[0]["messages"]
    assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user"
    assert any("Observations" in m["content"] and "utility" in m["content"] for m in msgs if m["role"] == "user")
    assert pos[0]["meta"]["gap_closed"] > 0


def _bundles():
    out = []
    for repo in ["a/one", "b/two", "c/three", "d/four", "e/five", "f/six"]:
        for i in range(5):
            out.append(TaskBundle(task_id=f"{repo}-{i}", family="swe", instruction="x", environment={}, verifier={},
                                  provenance=Provenance(source="mutation"), payload={"repo": repo}))
    return out


def test_split_is_group_disjoint_and_meta_task_hides_sealed(tmp_path):
    splits = split_family(_bundles(), dev_frac=0.2, sealed_frac=0.2, seed=1)
    repos = {k: {b.payload["repo"] for b in v} for k, v in splits.items()}
    assert not (repos["sealed"] & repos["dev"]) and not (repos["sealed"] & repos["train"])
    d = build_meta_task(tmp_path, MetaTaskSpec(name="swe-v0", family="swe", initial_sealed_score=0.2), splits)
    env_files = {p.name for p in (d / "environment").iterdir()}
    assert env_files == {"Dockerfile", "key.json", "train_pool.jsonl", "dev.jsonl"}
    assert "sealed" not in (d / "environment" / "dev.jsonl").read_text()
    assert (tmp_path / "_scorer_private" / "swe-v0" / "sealed.jsonl").exists()
    assert abs(gap_closed(0.6, 0.2) - 0.5) < 1e-9


@pytest.mark.parametrize("sizes", [[60, 30, 5], [31, 31, 14], [50, 40, 5, 5], [1, 1, 1], [97, 1, 1, 1]])
def test_every_split_gets_a_group_when_repo_sizes_are_uneven(sizes):
    bundles = [TaskBundle(task_id=f"r{r}-{i}", family="swe", instruction="x", environment={}, verifier={},
                          provenance=Provenance(source="mutation"), payload={"repo": f"o/r{r}"})
               for r, n in enumerate(sizes) for i in range(n)]
    for seed in range(50):
        splits = split_family(bundles, seed=seed)
        repos = [{b.payload["repo"] for b in v} for v in splits.values()]
        assert all(repos), (seed, {k: len(v) for k, v in splits.items()})
        assert sum(map(len, repos)) == len(sizes) and sum(map(len, splits.values())) == len(bundles)


def test_pool_evaluator_selects_by_config_and_trains_on_verified_data():
    pool = []
    for i in range(40):
        mut = "off_by_one" if i % 2 else "swap_args"
        pool.append(TaskBundle(task_id=f"t{i}", family="swe", instruction="x", environment={},
                               verifier={"fail_to_pass": ["a"] * (1 + i % 5)}, provenance=Provenance(source="mutation"),
                               payload={"repo": f"r/{i % 4}", "mutator": mut}, meta={"decontam": {"passed": True}}))
    seen = {}

    def rollout_fn(tasks, cfg):
        out = []
        for b in tasks:
            for j in range(cfg["k"]):
                ok = (b.payload["mutator"] == "off_by_one") and j % 2 == 0     # learnable: pass rate 0.5
                out.append(Trajectory(task_id=b.task_id, family="swe", action_format="xml_tool_call", model="teacher",
                                      messages=[{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
                                                {"role": "assistant", "content": f"a{j}"}, {"role": "user", "content": "o"},
                                                {"role": "assistant", "content": f"b{j}"}],
                                      exit_reason="submitted", reward=1.0 if ok else 0.0, verified=True, steps=2,
                                      verify_detail={"reason": "solved" if ok else "tests_failed"}))
        return out

    def train_fn(recs):
        seen["records"] = len(recs)
        return "ckpt"

    ev = PoolEvaluator(pool=pool, dev=pool[:5], rollout_fn=rollout_fn, train_fn=train_fn,
                       eval_fn=lambda ck, dev: {"score": 0.3 if ck else 0.1}, screen_tasks=10, train_tasks=20)
    cfg = SPACES["swe"].apply(SPACES["swe"].default(), {"mutator_weights": {"swap_args": 0.0}, "k": 4})
    sel = ev.select(cfg, 20, salt=0)
    assert sel and all(b.payload["mutator"] == "off_by_one" for b in sel)
    assert ev.screen(cfg)["ok"]
    res = ev.evaluate(cfg)
    assert res["utility"] == 0.3 and res["metrics"]["base_dev_score"] == 0.1 and seen["records"] > 0
