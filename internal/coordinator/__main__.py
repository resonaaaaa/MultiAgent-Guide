"""Run node A and generate one guide interactively."""

import argparse
import asyncio
from pathlib import Path

import httpx

from contracts.task import Preference
from internal.coordinator.runtime import CoordinatorRuntime, render_markdown
from internal.registry import NodeRegistry
from internal.transport import TCPServer


async def resolve_commit(repository_url: str, repository_ref: str) -> str:
    parts = repository_url.rstrip("/").removesuffix(".git").split("/")
    if len(parts) < 2:
        raise ValueError("仓库地址无效")
    owner, repo = parts[-2:]
    async with httpx.AsyncClient(timeout=20, headers={"Accept": "application/vnd.github+json"}) as client:
        response = await client.get(f"https://api.github.com/repos/{owner}/{repo}/commits/{repository_ref}")
        response.raise_for_status()
        return response.json()["sha"]


async def run(args: argparse.Namespace) -> None:
    server = TCPServer(args.host, args.port, node_id="coordinator")
    registry = NodeRegistry(server)
    runtime = CoordinatorRuntime(server, registry)
    await server.start()
    print(f"Coordinator 已监听 {args.host}:{args.port}，等待 B/C/D 注册……")
    try:
        repository_url = args.repository or input("GitHub 仓库地址：").strip()
        commit_sha = await resolve_commit(repository_url, args.ref)
        guide = await runtime.generate(repository_url, commit_sha, Preference(args.preference))
        text = render_markdown(guide)
        Path(args.output).write_text(text, encoding="utf-8")
        print(text)
        print(f"\n已保存到 {args.output}")
    finally:
        await server.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Open-source guide Coordinator")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument("--repository")
    parser.add_argument("--ref", default="main")
    parser.add_argument("--preference", choices=[item.value for item in Preference],
                        default=Preference.CAPABILITY_FIRST.value)
    parser.add_argument("--output", default="guide.md")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
