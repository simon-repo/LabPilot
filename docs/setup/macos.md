# macOS 安装指南

> 历史平台指南：当前 LabPilot 交付仅实际验收 Windows 启动器。下述旧 `scripts/start-local.sh` 可能绑定所有网络接口且重新同步依赖；使用前需审核监听地址及配置，不建议直接运行。配置及安全要求以根目录 README 为准。

本指南用于在 macOS 上完整安装并启动 Agent Py。应用服务在本机运行，Docker 只运行 etcd、MinIO、Milvus、Attu 和 Alertmanager。

## 1. 安装基础工具

安装 Homebrew 后执行：

```bash
brew install git node uv
brew install --cask docker
```

启动 Docker Desktop，并确认命令可用：

```bash
git --version
node --version
npm --version
uv --version
docker --version
```

## 2. 安装官方 CLS MCP Server

```bash
npm install -g cls-mcp-server@1.0.4
cls-mcp-server --help
```

## 3. 获取并启动项目

```bash
git clone <你的私有仓库地址> agent_py
cd agent_py
./scripts/start-local.sh
```

首次启动会安装项目依赖、执行 SQLite 迁移、启动基础设施容器，并在本机启动 MCP、后端和前端。打开 `http://127.0.0.1:5173` 开始使用。

## 4. 配置

从安全模板创建被 Git 忽略的本地配置：

```bash
cp config/project.template.json config/project.json
cp config/user.project.template.json config/user.project.json
```

在本地配置中填写或核对 Qwen API Key、CLS `secretId`/`secretKey`、`region`、`logsetId`、`topicId` 和本机地址。字段说明见[配置与运维教程](../operations-and-monitoring.md)。
