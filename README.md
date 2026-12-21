# MultiAgent-Guide

MultiAgent-Guide 是一个基于竞标调度的开源项目上手指南生成器。输入公开 GitHub 仓库地址和分支名，三个工作节点分工分析项目资料，Coordinator 将结果汇总为一份中文 Markdown 指南。

指南包含**安装与依赖、最小运行示例、常见问题**三部分。每部分会标明执行节点、任务状态和可用的来源链接。仓库文件链接固定到本次分析的提交，方便读者回查原文。指南中的命令由用户自行执行和验证。

## 四个节点如何协作

| 节点 | 职责 | 主要资料 |
| --- | --- | --- |
| A · Coordinator | 解析提交 SHA、公布任务、评标派单、汇总指南 | 仓库地址、竞标信息、任务结果 |
| B · 安装与依赖 | 提取 Python 版本、依赖和安装命令，也可低成本提取最小示例 | README、依赖清单、安装文档 |
| C · 最小示例 | 核对运行入口、示例代码、输入和预期输出 | README、examples、快速入门文档 |
| D · 常见问题 | 整理故障现象、适用条件和解决方法 | FAQ、故障排查文档、公开 Issues |

各节点通过 TCP 长连接通信。每条消息由 4 字节大端长度前缀和 UTF-8 JSON 消息体组成。

```mermaid
sequenceDiagram
    participant A as Coordinator
    participant W as 工作节点 B、C、D
    W->>A: REGISTER 注册
    A-->>W: REGISTER_ACK 确认
    W->>A: CAPABILITY_REPORT 上报能力
    A->>W: TASK_ANNOUNCE 公布三个子任务
    W-->>A: BID 按支持的任务分别报价
    A->>W: ASSIGN 向各子任务的中标节点派单
    W-->>A: RESULT 返回结论、来源和耗时
    A->>A: 汇总并写入 guide.md
```

### 调度策略

Coordinator 对每个子任务分别计算得分，选择得分最高的节点。能力分和报价均为配置文件中的 0–100 数值，报价用于比较相对成本。

| `--preference` | 评分公式 | 默认配置下的最小示例中标者 |
| --- | --- | --- |
| `capability_first`（默认） | 0.7 × 能力分 + 0.3 × (100 − 报价) | C，核对示例代码和入口 |
| `cost_first` | 0.3 × 能力分 + 0.7 × (100 − 报价) | B，仅分析根目录 README |

以上结果以 B、C 都在竞标窗口内报价为前提。不同节点可并行处理任务，同一节点中标多个任务时按队列顺序执行。

## 本地快速开始

一台电脑即可运行四个进程。请使用 Python 3.12 或更高版本，并在仓库根目录执行以下命令。完整运行需要能访问 GitHub API 和 DeepSeek API。只想验证代码时，可直接运行下方的离线测试。

### 1. 获取项目并安装依赖

```bash
git clone https://github.com/resonaaaaa/MultiAgent-Guide.git
cd MultiAgent-Guide
python -m venv .venv
```

在每个终端中激活同一个虚拟环境。Windows PowerShell 使用下面的命令。

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux 或 macOS 使用下面的命令。

```bash
source .venv/bin/activate
```

依赖只需安装一次。

```bash
python -m pip install "pydantic>=2,<3" "httpx>=0.27"
python -m internal.coordinator --help
```

若提示 `No module named internal.coordinator`，请确认当前目录是仓库根目录，并检查本地分支是否包含补齐 Coordinator 的 [PR #4](https://github.com/resonaaaaa/MultiAgent-Guide/pull/4)。

### 2. 在三个终端中启动工作节点

每个工作节点都需要环境变量 `DEEPSEEK_API_KEY`。可选设置 `GITHUB_TOKEN`，用于工作节点读取公开仓库资料。请将密钥保存在本机环境中，避免写入仓库配置。

Windows PowerShell 可在每个工作节点终端中输入密钥。

```powershell
$env:DEEPSEEK_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'DeepSeek API Key' -AsSecureString)).Password
```

Linux 或 macOS 的 Bash 可使用以下命令。

```bash
read -rs -p 'DeepSeek API Key: ' DEEPSEEK_API_KEY
export DEEPSEEK_API_KEY
```

在三个终端分别执行一条命令。默认连接地址为 `127.0.0.1:9000`。

```bash
# 终端 1
python -m internal.agent --config configs/agent-c.json

# 终端 2
python -m internal.agent --config configs/agent-d.json

# 终端 3
python -m internal.agent --config configs/agent-b.json
```

Coordinator 启动前，工作节点会记录 `worker.connect_failed` 并自动重试。提前启动三个节点有助于让 C 赶上竞标。当前只要在线节点覆盖全部任务类型，A 就会开始调度，B 和 D 两个节点也能满足这一条件。

### 3. 在第四个终端生成指南

```bash
python -m internal.coordinator --host 127.0.0.1 --port 9000 --repository https://github.com/psf/requests --ref main --preference capability_first --output guide.md
```

将 `--repository` 和 `--ref` 换成目标仓库及其实际分支名。Coordinator 会先把分支解析为具体提交，再派发任务。工作节点日志中应依次出现 `worker.registered`、`worker.bid_sent`，中标节点还会输出 `worker.result_sent`。

打开根目录下的 `guide.md`，检查每个章节的状态。

| 状态 | 含义 |
| --- | --- |
| `SUCCEEDED` | 节点已完成分析，仍需在目标环境验证命令 |
| `PARTIAL` | 部分资料获取失败，节点返回了可用结论 |
| `FAILED` | 任务失败，可按任务 ID 和子任务 ID 查阅工作节点日志 |

每次生成结束后 Coordinator 会退出。保留工作节点运行，再用 `--preference cost_first --output guide-cost.md` 替换上面命令中的策略和输出参数，即可比较两份指南。完成后按 Ctrl+C 停止各工作节点。

## 离线测试

```bash
python -m pip install pytest pytest-asyncio
python -m pytest -q
```

测试使用本机回环 TCP 和模拟的 GitHub、DeepSeek 响应，无需虚拟机或 API Key。覆盖范围包括消息分帧、连接管理、节点注册、竞标评分、任务执行、来源校验和 Markdown 汇总。

## Linux 多机部署

在 A、B、C、D 四台应用主机上分别准备项目和 `.venv`。部署脚本默认连接 `192.168.56.10:9000`，可通过 `COORDINATOR_HOST` 和 `COORDINATOR_PORT` 覆盖。工作节点需配置上文的 API Key。

```bash
# B、C、D 各自在对应主机运行一条
bash deploy/start-agent.sh b
bash deploy/start-agent.sh c
bash deploy/start-agent.sh d

# A
bash deploy/start-coordinator.sh --repository https://github.com/psf/requests --ref main --output guide.md
```

跨网段实验另需路由节点 VM-R。地址规划、路由和验收记录见 [多机部署说明](docs/C部署说明.md)。

## 代码与设计文档

| 目录 | 内容 |
| --- | --- |
| `contracts/` | 消息、能力、竞标、派单和结果的数据结构 |
| `internal/protocol/`、`internal/transport/`、`internal/registry/` | 消息编解码、TCP 通信、节点注册与能力查询 |
| `internal/coordinator/` | 调度策略、结果汇总和命令行入口 |
| `internal/agent/`、`configs/` | 工作节点实现、竞标参数和资料读取上限 |
| `internal/repository/`、`internal/llm/` | GitHub 与 DeepSeek 客户端 |
| `tests/`、`deploy/` | 自动化测试与部署脚本 |

[工作节点说明](docs/工作节点说明.md) 给出了竞标消息样例、资料选择规则和日志字段。[通用接口 V1.0](docs/通用接口.md) 记录了早期静态派单方案，当前工作节点使用上图中的竞标流程。

当前版本每次生成一份指南。[项目总体愿景](docs/总体愿景.md) 中的用户环境采集、按执行反馈逐步推进部署和多轮协作诊断仍属于后续目标。
