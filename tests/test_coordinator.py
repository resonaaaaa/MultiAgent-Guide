from contracts.task import Bid, Preference
from contracts.task_result import Evidence, Finding, ResultStatus, TaskResult
from internal.coordinator.runtime import CoordinatorRuntime, GuideRun, render_markdown


def test_cost_first_selects_low_cost_agent() -> None:
    candidates = [
        ("agent-b", Bid(subtask_id="example", capability_score=70, quote=15)),
        ("agent-c", Bid(subtask_id="example", capability_score=95, quote=45)),
    ]
    assert CoordinatorRuntime.select_winner(candidates, Preference.COST_FIRST) == "agent-b"


def test_capability_first_selects_specialist() -> None:
    candidates = [
        ("agent-b", Bid(subtask_id="example", capability_score=70, quote=15)),
        ("agent-c", Bid(subtask_id="example", capability_score=95, quote=45)),
    ]
    assert CoordinatorRuntime.select_winner(candidates, Preference.CAPABILITY_FIRST) == "agent-c"


def test_select_winner_rejects_empty_bids() -> None:
    try:
        CoordinatorRuntime.select_winner([], Preference.COST_FIRST)
    except ValueError as exc:
        assert "without bids" in str(exc)
    else:
        raise AssertionError("empty bids must fail")


def test_markdown_contains_findings_and_pinned_sources() -> None:
    result = TaskResult(
        task_id="task-1",
        subtask_id="install",
        agent_id="agent-b",
        status=ResultStatus.SUCCEEDED,
        findings=[Finding(id="f1", text="使用 pip 安装", source_ids=["e1"])],
        sources=[Evidence(id="e1", source="https://example.test/blob/abc/README.md",
                          locator="L1-L3", claim="安装说明")],
    )
    guide = GuideRun("run-1", "task-1", "https://example.test/repo", "a" * 40, (result,))
    text = render_markdown(guide)
    assert "使用 pip 安装" in text
    assert "https://example.test/blob/abc/README.md" in text
    assert "`agent-b`" in text
