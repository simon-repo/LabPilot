import json
from pathlib import Path

from super_ai.project_config import load_project_config

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = REPO_ROOT / "config"


def test_local_project_configs_are_ignored_and_templates_are_sanitized() -> None:
    ignore_patterns = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "config/project.json" in ignore_patterns
    assert "config/user.project.json" in ignore_patterns
    base = json.loads((CONFIG_DIR / "project.template.json").read_text(encoding="utf-8"))
    user = json.loads((CONFIG_DIR / "user.project.template.json").read_text(encoding="utf-8"))
    for cfg in (base, user):
        assert cfg["llm"]["apiKey"] == ""
        assert cfg["clsMcpServer"]["secretId"] == ""
        assert cfg["clsMcpServer"]["secretKey"] == ""
        assert cfg["clsLogUpload"]["logsetId"] == ""
        assert cfg["clsLogUpload"]["topicId"] == ""
    assert base["aiopsDemo"]["password"] == ""
    assert base["minio"] == {"accessKey": "", "secretKey": ""}


def test_project_config_contains_development_provider_config(tmp_path: Path) -> None:
    base = json.loads((CONFIG_DIR / "project.template.json").read_text(encoding="utf-8"))
    user = json.loads((CONFIG_DIR / "user.project.template.json").read_text(encoding="utf-8"))
    assert base["llm"]["chatModel"] == ""
    assert base["llm"]["embeddingModel"] == ""
    assert base["clsLogUpload"]["region"] == ""
    # A deliberately non-secret sentinel verifies merge precedence without reading user credentials.
    user["llm"]["apiKey"] = "test-only-not-a-real-key"
    path = tmp_path / "project.json"
    path.write_text(json.dumps(base), encoding="utf-8")
    (tmp_path / "user.project.json").write_text(json.dumps(user), encoding="utf-8")
    llm = load_project_config(path)["llm"]
    assert llm["apiKey"] == "test-only-not-a-real-key"
    assert llm["baseUrl"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert llm["chatModel"] == "qwen3.7-max"
    assert llm["embeddingModel"] == "text-embedding-v4"
    assert llm["embeddingDimensions"] == 1024
    assert llm["rerankModel"] == "qwen3-vl-rerank"
    assert "modelCapabilities" not in base["llm"]
    assert llm["modelCapabilities"]["qwen3.7-max"]["contextWindowTokens"] == 1_000_000
    assert llm["maxRetries"] == 2


def test_project_config_declares_local_alertmanager_without_empty_sources() -> None:
    config = json.loads((CONFIG_DIR / "project.template.json").read_text(encoding="utf-8"))
    sources = config["prometheusAlerts"]["sources"]
    assert sources == [{
        "id": "local-alertmanager",
        "type": "alertmanager-v2",
        "alertsApi": "http://127.0.0.1:9093/api/v2/alerts",
    }]
