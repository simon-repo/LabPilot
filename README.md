# LabPilot · 科研智能运维 Agent 系统

**面向科研训练任务的告警分析、日志取证与可追溯故障诊断工作台。**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white) ![Vue](https://img.shields.io/badge/Vue-3-42B883?logo=vue.js&logoColor=white) ![LangGraph](https://img.shields.io/badge/LangGraph-Agent-334155) ![Milvus](https://img.shields.io/badge/Milvus-RAG-00A1EA) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[核心功能](#当前功能) · [系统架构](#系统架构) · [快速启动](#本地开发) · [故障演示](#科研故障演示) · [测试验证](#测试与验证) · [安全边界](#安全与使用边界)

> **项目定位**：本地运行的 AIOps / Agent 工程实践。使用真实模型 API 与日志服务，提供合成科研故障演示；不要求本机安装 PyTorch 或 CUDA，也不自动执行 GPU 修复操作。

## 项目背景

科研训练任务异常时，排查人员通常需要在告警、日志平台、运行手册和历史案例之间反复切换。LabPilot 将这些信息统一到一个工作台，通过 RAG 知识检索、MCP 工具调用与 LangGraph 状态图完成证据收集和报告生成，减少手工检索的重复操作，并保留可复核的诊断过程。

## 当前功能

| 模块 | 功能 |
| --- | --- |
| 对话 Agent | 用户认证、流式聊天、会话历史、Prompt / Skill 配置、工具调用、知识引用和反馈 |
| 知识库 | Markdown / PDF 上传、固定字符 / Markdown 标题 / 段落切分、后台索引、分片预览及检索来源追溯 |
| AIOps 智能诊断 | 活跃告警、诊断计划、MCP 日志查询、证据归属校验、SSE 执行状态、结构化报告与历史案例 |
| MCP 连接 | 连接配置、启停、工具发现、超时与重试、工具调用审计 |
| 本地工程化 | SQLite 持久化、Alembic 迁移、Docker Compose 基础设施、运行状态检查、一键启停 |

## 系统架构

```mermaid
flowchart TB
    UI["Vue 3 / TypeScript / Pinia<br/>对话 · 知识库 · 智能诊断 · MCP 管理"]
    API["FastAPI<br/>认证 · REST API · SSE · 后台任务"]
    CHAT["LangChain 对话 Agent"]
    subgraph DIAG["LangGraph 诊断工作流"]
        P[Planner] --> E[Executor] --> R[Replanner]
        R -->|存在剩余步骤| E
        R -->|完成| F[Report]
    end
    subgraph RET["RAG 检索"]
        D[Dense / Milvus] --> RR[RRF]
        B[BM25L] --> RR
        RR --> RK[Rerank]
    end
    MCP["CLS MCP Server / SSE"]
    CLS["腾讯云 CLS"]
    AM[Alertmanager]
    LLM["阿里云百炼<br/>Chat / Embedding / Rerank"]
    DB[(SQLite)]
    UI <-->|REST / SSE| API
    API --> CHAT
    API --> P
    API --> DB
    AM -->|活跃告警| API
    P --> RET
    CHAT --> RET
    CHAT --> MCP
    E -->|受控 SearchLog| MCP
    MCP <--> CLS
    CHAT --> LLM
    F --> LLM
    RET --> LLM
```

### 技术栈

| 分层 | 技术选型 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Pinia、Vite、Vitest |
| 后端 | Python、FastAPI、LangChain、LangGraph、Pydantic |
| 模型服务 | Qwen OpenAI-compatible API、text-embedding-v4（1024 维）、qwen3-vl-rerank |
| RAG | Milvus（HNSW / COSINE）、BM25L、RRF、Rerank |
| 外部集成 | MCP、腾讯云 CLS、Alertmanager |
| 存储及基础设施 | SQLite、SQLAlchemy、Alembic、etcd、MinIO、Docker Compose、Attu |
| 工程工具 | uv、npm workspaces、pytest、共享 API / SSE 契约 |

## 核心技术设计

### 1. 混合检索与可解释 RAG

知识文档经过解析、Chunking 和 Embedding 后写入 Milvus。查询时将向量检索与 BM25L 关键词检索结合，通过 RRF（Reciprocal Rank Fusion）融合排名，再调用 Rerank 模型重排候选分片。

```mermaid
flowchart LR
    Q[用户问题] --> D[向量召回]
    Q --> B[BM25L 召回]
    D --> R[RRF 融合]
    B --> R
    R --> K[Rerank 精排]
    K --> C[证据上下文]
    C --> A[回答与来源引用]
```

前端可展示文档来源、Chunk 内容、向量 / BM25 排名和重排序分数。普通对话按需调用知识检索工具，而非对所有请求强制执行 RAG。

### 2. 可追溯的 Agent 诊断

| 节点 | 职责 |
| --- | --- |
| Planner | 根据告警上下文检索 SOP 和案例，形成诊断计划 |
| Executor | 调用日志工具并保存执行结果及证据 |
| Replanner | 根据执行进度和状态选择后续节点 |
| Report | 结合告警、日志和知识内容生成诊断报告 |

当前科研示例实际执行一次 SearchLog 步骤。Replanner 主要承担状态判断和条件路由，不将此示例描述为复杂的多轮自主重规划。

### 3. 事件级日志证据约束

- 从告警标签中提取 `service` 和 `incident_id`，使用告警时间约束查询窗口。
- 对已关联事件的 SearchLog 查询参数实施程序化约束，避免模型覆盖关键查询条件。
- 对工具返回的事件归属进行校验；不将不匹配的日志作为当前故障证据。
- 历史诊断案例用于排查参考，不替代当前事件日志。

当告警缺少事件 ID 时保留通用诊断路径，因此不能假设所有来源的告警都具有同等粒度的事件隔离。

### 4. 可观测性与工程可靠性

工具调用记录、诊断任务、证据及报告通过 SQLite 持久化；知识检索工具采用结构化 JSON 摘要，避免直接截断造成前端解析异常。SSE 提供实时执行反馈，历史任务可重新打开；当前前端实时事件列表刷新后不会完整回放。

## 本地开发

### 1. 环境要求

推荐使用已经实际验证的 Windows x64 + WSL 2 + Docker Desktop 环境：

- Python 3.12（本地验证版本为 3.12.7）及 uv
- Node.js 22.x、npm 10.x、Git
- Docker Desktop（Linux containers）及 Docker Compose
- 腾讯云 CLS MCP Server 1.0.4
- 可访问阿里云百炼与腾讯云 CLS 的网络及有权限的账户

建议预留足够磁盘和内存用于 Milvus 和依赖安装。以下命令以 PowerShell 为例，从本仓库根目录执行；启动器本身针对 Windows。旧版 macOS / Linux 指南与启动器作为历史参考保留，未在当前版本重新验收，且旧 MCP 入口可能监听所有网络接口，不建议直接使用。

### 2. 首次初始化

启动 Docker Desktop 后，安装依赖（不需要将 `node_modules` 或 `.venv` 从其他电脑复制过来）：

```powershell
npm.cmd ci
npm.cmd install -g cls-mcp-server@1.0.4

cd apps/backend
uv sync --locked --python 3.12
cd ../..
```

先创建本机私有配置，模板不包含云服务密钥：

```powershell
Copy-Item config/project.template.json config/project.json
Copy-Item config/user.project.template.json config/user.project.json
```

编辑 `config/user.project.json`，保留模板其余字段：

| 字段 | 说明 |
| --- | --- |
| `llm.apiKey` | 自己的阿里云百炼 API Key |
| `llm.chatModel` | 模板为 `qwen3.7-max`，以账户实际可调用型号为准 |
| `llm.embeddingModel` | `text-embedding-v4`，维度保持 1024 |
| `llm.modelCapabilities` | 如更换 Chat 模型，核对并同步上下文窗口配置 |
| `clsMcpServer.secretId` / `secretKey` | 专用 CAM 子用户的最小权限访问凭据 |
| `clsLogUpload.region` | 默认 `ap-guangzhou` |
| `clsLogUpload.endpoint` | 与实际日志主题地域匹配，默认广州公网接入点 |
| `clsLogUpload.logsetId` / `topicId` | 自己创建的日志集 ID / 日志主题 ID |

在 CLS 控制台创建专用测试主题，在写入前开启全文索引及 `service`、`incident_id` 等键值索引（text）；为上传及 SearchLog 检索授予必要权限。不要开启匿名访问。模型与日志服务可能产生费用。

两个本机 JSON 已被 `.gitignore` 忽略，不要提交或共享其中的真实凭据。`config/project.template.json` 已配置本地 Alertmanager，勿恢复空地址的外部告警源。

### 3. 首次准备 Docker 镜像

```powershell
docker compose -f infra/compose.yaml config --images
docker compose -f infra/compose.yaml pull
```

当前 Compose 使用以下镜像：`prom/alertmanager:v0.28.1`、`quay.io/coreos/etcd:v3.5.18`、`minio/minio:RELEASE.2024-12-18T13-15-44Z`、`milvusdb/milvus:v3.0-beta`、`zilliz/attu:v2.5.12`。

如果 MinIO 或 Alertmanager 原仓库无法访问，以下是此前本地演示实际使用并验证的替代来源和本地标签方案；使用前应核对发布方、镜像摘要及版本，不能把重新打标签当成供应链身份验证：

```powershell
docker pull quay.io/prometheus/alertmanager:v0.28.1
docker tag quay.io/prometheus/alertmanager:v0.28.1 prom/alertmanager:v0.28.1
docker pull milvusdb/minio:RELEASE.2024-12-18T13-15-44Z
docker tag milvusdb/minio:RELEASE.2024-12-18T13-15-44Z minio/minio:RELEASE.2024-12-18T13-15-44Z
```

仅在需要时执行替代方案。再检查全部镜像是否存在：

```powershell
docker compose -f infra/compose.yaml config --images | ForEach-Object { docker image inspect $_ --format '{{.Id}}' }
```

### 4. 日常一键启动（Windows）

```powershell
.\scripts\start-labpilot.cmd
```

启动器使用已安装依赖和本地镜像（`--pull never`），检查端口、初始化 SQLite 迁移，并依次启动本机 MCP、FastAPI 和 Vue。针对 CLS MCP 1.0.4，启动器创建仅监听 `127.0.0.1` 的本地入口副本，不修改原安装文件。

浏览器访问 **http://127.0.0.1:5173**，注册独立演示账号。

| 地址 | 功能 |
| --- | --- |
| http://127.0.0.1:5173 | 前端工作台 |
| http://127.0.0.1:8000/docs | FastAPI 接口文档 |
| http://127.0.0.1:8000/health | 后端存活检查 |
| http://127.0.0.1:8000/health/mcp | MCP 连接与工具发现 |
| http://127.0.0.1:8000/ready | 外部依赖就绪检查 |
| http://127.0.0.1:9093 | Alertmanager |
| http://127.0.0.1:8001 | Attu |
| http://127.0.0.1:9001 | MinIO 本机管理界面 |

Docker Compose **只**负责基础设施。需要单独启动时可用 `docker compose -f infra/compose.yaml up -d --pull never --wait`；应用由本机启动器管理。旧的 `scripts/start-local.sh` 和 `scripts\start-local.bat` 保留用于历史兼容参考，不是本版本推荐入口。

### 5. 停止系统

在启动器窗口按 `Ctrl+C`，按提示确认终止批处理。启动器停止其管理的应用进程和项目容器，保留数据库、卷及镜像。

```powershell
# 可选：关闭应用时保留 Docker 容器
.\scripts\start-labpilot.cmd --keep-infra

# 应用已停止时，单独关闭项目容器
.\scripts\stop-labpilot-infra.cmd
```

不要使用 `docker compose down -v` 来日常关停。运行日志位于 `apps/backend/var/labpilot-local/`，属于本机私有数据。

## 科研故障演示

### 场景：PyTorch 训练任务异常退出

1. 登录工作台，在「知识库」上传 [`demo/labpilot-cuda-oom-sop.md`](demo/labpilot-cuda-oom-sop.md)，选择 Markdown 标题 / 章节切分，确认索引就绪。
2. 在后端目录运行模拟脚本。默认仅预览；只有 `--apply` 才会上传三条合成日志至配置的 CLS 主题，并向本地 Alertmanager 发布一条有效期约两小时的告警。

```powershell
cd apps/backend
uv run --locked python scripts/labpilot_demo_seed.py
# 确认使用专用测试主题后再执行：
uv run --locked python scripts/labpilot_demo_seed.py --apply
```

3. 进入「智能诊断」，刷新活跃告警并选择 `TrainingJobFailed`，检查告警对应的事件 ID。
4. 点击诊断，观察 Planner、Executor、Replanner、Report 及 SSE 进度；展开 `knowledge_retrieval` 和 `SearchLog`。
5. 核对三条日志和报告的 `incident_id`，查看诊断建议及历史案例归档。

| 合成事件 | 预期证据 |
| --- | --- |
| training_started | ResNet50，Batch Size 128，模拟 RTX 3090 |
| cuda_oom | `torch.OutOfMemoryError`，申请 512 MiB 显存失败 |
| training_exit | 退出码 1 |

示例用于验证诊断工作流，**未真实运行 GPU 训练任务**。报告应区分直接错误、待验证诱因和人工恢复建议，不得宣称已修复故障。

## 测试与验证

在项目根目录运行：

```powershell
npm.cmd run frontend:typecheck
npm.cmd run contracts:typecheck
npm.cmd run frontend:test
npm.cmd run frontend:build
```

后端专项测试（测试临时目录专用于 pytest，会被 pytest 清理）：

```powershell
cd apps/backend
uv run --locked pytest tests/test_aiops_diagnostics.py tests/test_active_alerts.py tests/test_labpilot_evidence_scope.py -v --basetemp=.pytest_cache/labpilot-tests
```

还可运行 `uv run --locked pytest` 进行完整后端回归。测试依赖及外部服务按各用例要求准备；不要使用真实密钥作为测试断言或提交测试产物。

### 已记录的验证结果

以下是整理前的 Windows 本地验证记录，并非此次清理包重新执行的 CI 结果。

| 验证项 | 记录 |
| --- | --- |
| 前端测试 | 22 个文件、79 个用例通过（此前版本） |
| Agent / 告警 / 证据关联回归 | 5 + 4 + 7 = 16 项通过 |
| 基础设施 | 5 个容器正常运行，MCP 发现 19 个工具 |
| 受控日志案例 | 从 6 条混合日志（当前事件 3 条）到 3 条当前事件日志，目标事件占比 50% → 100% |
| 工具摘要与持久化 | 知识来源恢复展示；刷新后诊断记录与工具摘要仍可读取 |
| 启停与网络 | 一键启动、统一关闭、重启数据保留；当前网络下关闭系统代理后完整诊断成功 |

日志占比是特定合成数据集上的事件归属比例，不是生产环境诊断准确率，也不能单独归因于事件 ID 过滤（时间窗口同时调整）。

## 目录结构

```text
LabPilot/
├── apps/
│   ├── backend/         # FastAPI、Agent、RAG、迁移、测试和模拟脚本
│   └── frontend/        # Vue 工作台、组件、状态管理和前端测试
├── packages/
│   └── api-contracts/   # 共享 API / SSE 契约
├── config/              # 不含真实凭据的配置模板
├── infra/               # Docker Compose 与 Alertmanager 配置
├── demo/                # CUDA OOM 排查 SOP
├── scripts/             # 本地启动、关闭及文档工具
├── docs/                # 使用说明及历史项目文档
├── openspec/            # 规格及历史变更记录
├── package-lock.json    # 前端依赖锁定
└── README.md
```

后端依赖锁文件位于 `apps/backend/uv.lock`。开发机专有目录、缓存、日志、SQLite 数据和私有配置均不属于源码交付内容。

## 安全与使用边界

- 此项目为本地演示环境，不是生产环境部署方案。应用及 Docker 对外发布端口应仅绑定 `127.0.0.1`。
- MinIO Compose 使用公开的本地测试默认凭据；不要将其暴露在公网。正式部署须重新设计凭据、访问控制、网络隔离等机制。
- 真实云密钥只应保存在本机忽略的配置中；曾暴露的凭据应立即撤销或轮换。MCP 工具发现成功不等于所有工具均有调用权限。
- 无代理运行不等于离线运行；百炼与 CLS 仍需要外部网络和有效账户。
- 当前版本未完成生产级安全、并发、高可用、负载及成本验收；之前依赖审计仍有待处理项。

## 项目来源与使用授权

本仓库基于 Agent Py / Super AI 项目，包含其原有代码、设计规格及文档，并针对科研故障场景进行了工程适配与证据链优化。原项目 README 保留于 [docs/original-project-readme.md](docs/original-project-readme.md)，历史规格保留于 `openspec/`。

所提供的源码中未发现明确的项目级开源许可证。本仓库不自行授予第三方源代码的开源或再分发权限；公开发布、使用及分发须遵守原权利人的授权条款。详见 [NOTICE.md](NOTICE.md)。
