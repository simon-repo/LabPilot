# Windows 安装指南

LabPilot 当前本地启动器已在 Windows 11 + WSL 2 + Docker Desktop 环境验证。安装工具（例如 `winget`）时选择受支持版本，并准备 Python 3.12、Node.js 22、npm、uv、Git、Docker Desktop 和 `cls-mcp-server@1.0.4`。

完整的首次依赖安装、私有配置、镜像准备与启动步骤见[根目录 README](../../README.md#本地开发)。本版本推荐 `scripts/start-labpilot.cmd`，不使用旧启动器直接开放 MCP 服务。停止时使用 Ctrl+C，保留数据卷。

不要将本地 JSON 配置、数据库、运行日志或凭据提交 Git。
