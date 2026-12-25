# Docker Compose 基础设施

Compose 仅管理 etcd、MinIO、Milvus、Attu 和 Alertmanager。应用服务及 CLS MCP 在本机运行。首次准备镜像、配置与启动见[根目录 README](../README.md#本地开发)。

在仓库根目录执行：

```powershell
docker compose -f infra/compose.yaml up -d --pull never --wait
docker compose -f infra/compose.yaml ps
```

应用服务关闭后，日常停止容器并保留数据：

```powershell
docker compose -f infra/compose.yaml stop
```

所有公开端口限制为本机回环地址。MinIO 使用本地测试默认凭据，不适合公网或生产部署。真实模型密钥和 CLS 凭据仅保存在 Git 忽略的本地 JSON，禁止提交。
