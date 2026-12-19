# 成员 C：Coordinator 与四机部署

## 拓扑

| 节点 | 地址 | 启动内容 |
|---|---|---|
| VM-A | `192.168.56.10` | Coordinator |
| VM-R | `192.168.56.254` / `192.168.57.254` | IPv4 转发 |
| VM-B | `192.168.57.11` | agent-b |
| VM-C | `192.168.57.12` | agent-c |
| VM-D | `192.168.57.13` | agent-d |

B/C/D 到 A 的路由必须经过 `192.168.57.254`，A 返回 B/C/D 的路由必须经过
`192.168.56.254`。运行 `deploy/verify-network.sh` 验证地址、路由、SSH 和 Python。

## 安装

四台应用虚拟机使用 Python 3.12+，在仓库根目录执行：

```bash
sudo apt-get install -y python3.12-venv
python3 -m venv .venv
.venv/bin/python -m pip install pydantic httpx
```

测试节点额外安装 `pytest pytest-asyncio`，运行：

```bash
.venv/bin/python -m pytest -q
```

## 启动顺序

先在 A 启动监听，再启动 B/C/D。API Key 只放环境变量，不写入配置或 Git。

```bash
# VM-A
deploy/start-coordinator.sh --repository https://github.com/psf/requests \
  --ref main --preference capability_first --output guide.md

# VM-B / VM-C / VM-D；role 分别替换为 b、c、d
export DEEPSEEK_API_KEY='在本机填写'
deploy/start-agent.sh role
```

成本优先使用 `--preference cost_first`。Coordinator 会固定仓库 commit，广播三个
子任务，收集竞标，按权重派单并将 Agent 的结论和固定来源汇总为 Markdown。

没有真实 Key 时，可以运行自动化测试；不得把占位 Key 的 FAILED 结果作为最终演示。

## 验收记录

联调日志应依次出现 `REGISTER/REGISTER_ACK/CAPABILITY_REPORT`、`TASK_ANNOUNCE/BID`、
`ASSIGN/RESULT`。记录 `run_id`、`task_id`、中标节点、结果状态、`fetch_ms` 和
`model_ms`。最终演示还需保存完整成功指南及 VM-R 网络条件实验结果。
