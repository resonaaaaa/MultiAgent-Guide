"""Bid collection, assignment and result aggregation for node A."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from contracts.enums import MessageType
from contracts.message import Message
from contracts.task import Bid, Preference, Subtask, TaskAnnouncement, TaskAssignment, TaskType
from contracts.task_result import TaskResult
from internal.protocol import PROTOCOL_VERSION
from internal.registry import NodeRegistry
from internal.transport import TCPServer


@dataclass(frozen=True)
class GuideRun:
    run_id: str
    task_id: str
    repository_url: str
    commit_sha: str
    results: tuple[TaskResult, ...]


class CoordinatorRuntime:
    def __init__(self, transport: TCPServer, registry: NodeRegistry) -> None:
        self.transport = transport
        self.registry = registry
        self._bids: dict[tuple[str, str], list[tuple[str, Bid]]] = defaultdict(list)
        self._results: dict[tuple[str, str], TaskResult] = {}
        self._changed = asyncio.Condition()
        transport.register_handler(MessageType.BID, self._on_bid)
        transport.register_handler(MessageType.RESULT, self._on_result)

    def _message(self, kind: MessageType, receiver: str, payload: dict, *, run_id: str,
                 task_id: str, subtask_id: str | None = None) -> Message:
        return Message(version=PROTOCOL_VERSION, message_id=str(uuid4()), type=kind,
                       sender=self.transport.node_id, receiver=receiver, run_id=run_id,
                       task_id=task_id, subtask_id=subtask_id, timestamp=datetime.now(UTC),
                       payload=payload)

    async def _on_bid(self, message: Message) -> None:
        bid = Bid.model_validate(message.payload)
        if message.task_id is None or message.subtask_id != bid.subtask_id:
            return
        key = (message.task_id, bid.subtask_id)
        if all(agent != message.sender for agent, _ in self._bids[key]):
            self._bids[key].append((message.sender, bid))
        async with self._changed:
            self._changed.notify_all()

    async def _on_result(self, message: Message) -> None:
        result = TaskResult.model_validate(message.payload)
        if message.task_id != result.task_id or message.subtask_id != result.subtask_id:
            return
        self._results[(result.task_id, result.subtask_id)] = result
        async with self._changed:
            self._changed.notify_all()

    async def wait_for_agents(self, task_types: set[TaskType], timeout: float = 60) -> None:
        async def ready() -> bool:
            return all(self.registry.find_agents(kind.value) for kind in task_types)
        deadline = asyncio.get_running_loop().time() + timeout
        while not await ready():
            if asyncio.get_running_loop().time() >= deadline:
                missing = [kind.value for kind in task_types if not self.registry.find_agents(kind.value)]
                raise TimeoutError(f"等待 Agent 超时：{', '.join(missing)}")
            await asyncio.sleep(0.2)

    @staticmethod
    def _weights(preference: Preference) -> tuple[float, float]:
        return (0.3, 0.7) if preference == Preference.COST_FIRST else (0.7, 0.3)

    @classmethod
    def select_winner(
        cls, candidates: list[tuple[str, Bid]], preference: Preference
    ) -> str:
        """Select deterministically using capability and inverse-price weights."""
        if not candidates:
            raise ValueError("cannot select a winner without bids")
        capability_weight, price_weight = cls._weights(preference)
        winner, _ = max(
            candidates,
            key=lambda pair: (
                capability_weight * pair[1].capability_score
                + price_weight * (100 - pair[1].quote),
                pair[0],
            ),
        )
        return winner

    async def generate(self, repository_url: str, commit_sha: str,
                       preference: Preference = Preference.CAPABILITY_FIRST,
                       bid_window_ms: int = 2000, timeout: float = 180) -> GuideRun:
        run_id, task_id = str(uuid4()), str(uuid4())
        subtasks = (
            Subtask(subtask_id="install", task_type=TaskType.INSTALL_DEPENDENCIES,
                    description="提取 Python 版本、依赖和安装命令"),
            Subtask(subtask_id="example", task_type=TaskType.MINIMAL_EXAMPLE,
                    description="提取最小运行示例、输入和预期输出"),
            Subtask(subtask_id="issues", task_type=TaskType.COMMON_ISSUES,
                    description="整理常见问题及有来源的解决方法"),
        )
        await self.wait_for_agents({item.task_type for item in subtasks})
        announcement = TaskAnnouncement(task_id=task_id, repository_url=repository_url,
            repository_ref=commit_sha, preference=preference, bid_window_ms=bid_window_ms,
            subtasks=list(subtasks))
        receivers = {node.node_id for item in subtasks for node in self.registry.find_agents(item.task_type.value)}
        for receiver in sorted(receivers):
            await self.transport.send(self._message(MessageType.TASK_ANNOUNCE, receiver,
                announcement.model_dump(mode="json"), run_id=run_id, task_id=task_id))
        await asyncio.sleep(bid_window_ms / 1000)

        for subtask in subtasks:
            candidates = self._bids.get((task_id, subtask.subtask_id), [])
            if not candidates:
                raise RuntimeError(f"子任务 {subtask.subtask_id} 没有收到竞标")
            winner = self.select_winner(candidates, preference)
            assignment = TaskAssignment(task_id=task_id, subtask_id=subtask.subtask_id,
                task_type=subtask.task_type, description=subtask.description,
                repository_url=repository_url, commit_sha=commit_sha,
                material_scope=subtask.material_scope,
                output_requirements=subtask.output_requirements,
                timeout_seconds=subtask.timeout_seconds)
            await self.transport.send(self._message(MessageType.ASSIGN, winner,
                assignment.model_dump(mode="json"), run_id=run_id, task_id=task_id,
                subtask_id=subtask.subtask_id))

        expected = {(task_id, item.subtask_id) for item in subtasks}
        deadline = asyncio.get_running_loop().time() + timeout
        async with self._changed:
            while not expected.issubset(self._results):
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise TimeoutError("等待 Agent 结果超时")
                await asyncio.wait_for(self._changed.wait(), timeout=remaining)
        return GuideRun(run_id, task_id, repository_url, commit_sha,
                        tuple(self._results[key] for key in sorted(expected)))


def render_markdown(run: GuideRun) -> str:
    lines = ["# 开源项目上手指南", "", f"- 仓库：{run.repository_url}",
             f"- 固定提交：`{run.commit_sha}`", f"- 运行 ID：`{run.run_id}`", ""]
    titles = {"install": "安装与依赖", "example": "最小运行示例", "issues": "常见问题"}
    for result in run.results:
        lines += [f"## {titles.get(result.subtask_id, result.subtask_id)}", "",
                  f"状态：{result.status.value}；执行节点：`{result.agent_id}`", ""]
        for finding in result.findings:
            lines.append(f"- {finding.text}")
        if result.sources:
            lines += ["", "来源："]
            for source in result.sources:
                locator = f"（{source.locator}）" if source.locator else ""
                lines.append(f"- [{source.claim}]({source.source}){locator}")
        lines.append("")
    return "\n".join(lines)
