"""Run python -m eval.v36_reliability_benchmark after the local data/ML/RAG pipeline."""

import hashlib
import json
import os
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from ortools.sat.python import cp_model

from src.api.main import app
from src.config import ROOT_DIR, settings
from src.data.leakage_audit import ALL_MODEL_FEATURES
from src.ops.drift_monitor import LIMITS

OUTPUT = ROOT_DIR / "docs/audit/v36_engineering_reliability_audit"
OPS = "/api/v1/ops/"
BATCH = "/api/optimize/batch"
ONLINE = "/api/v1/online-decision/"
CHAT = "/api/v1/copilot/chat"
LANGUAGES = {
    "en": "What if the carrier rolls my booking?",
    "zh-CN": "船公司甩柜怎么办？",
    "zh-TW": "船公司甩櫃怎麼辦？",
    "ja": "船積みが延期された場合は？",
    "es": "¿Qué hago si se retrasa el envío?",
}


@contextmanager
def offline():
    """Fail even when a provider catches and suppresses a connection failure."""
    with (
        patch.dict(
            os.environ, OPENAI_API_KEY="", LLM_PROVIDER="offline", ANONYMIZED_TELEMETRY="False"
        ),
        patch.object(settings, "openai_api_key", ""),
        patch.object(settings, "llm_provider", "offline"),
        patch.object(socket.socket, "connect", side_effect=OSError("offline")) as connect,
        patch.object(socket.socket, "connect_ex", side_effect=OSError("offline")) as connect_ex,
        patch.object(socket, "getaddrinfo", side_effect=OSError("offline")) as resolver,
        patch.object(socket.socket, "sendto", side_effect=OSError("offline")) as sendto,
        TestClient(app) as client,
    ):
        yield client
        connect.assert_not_called()
        connect_ex.assert_not_called()
        resolver.assert_not_called()
        sendto.assert_not_called()


def contract(spec):
    """Pin status codes, media types, schemas and transitively referenced components."""
    components = spec["components"]["schemas"]

    def digest(responses):
        contents = {code: r.get("content", {}) for code, r in responses.items()}
        refs = {}

        def visit(obj):
            if isinstance(obj, dict):
                if "$ref" in obj:
                    name = obj["$ref"].split("/")[-1]
                    if name not in refs:
                        refs[name] = components[name]
                        visit(refs[name])
                for v in obj.values():
                    visit(v)
            elif isinstance(obj, list):
                for v in obj:
                    visit(v)

        visit(contents)
        return hashlib.sha256(json.dumps([contents, refs], sort_keys=True).encode()).hexdigest()

    return {
        method.upper() + " " + path: digest(op["responses"])
        for path, methods in spec["paths"].items()
        for method, op in methods.items()
    }


def cases(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    order = client.get("/api/orders?limit=1").json()["items"][0]
    scenario = client.get("/api/v1/freight/scenarios").json()["scenario_ids"][0]
    for path in (
        "/health",
        "/api/health",
        "/api/metrics",
        "/api/orders",
        "/api/orders/template",
        "/api/cvar-isolation/summary",
        "/api/cvar-stress/summary",
        "/api/validation/summary",
        "/api/stochastic/summary",
        "/api/remediation/summary",
        "/api/v1/lcl/presets",
        "/api/v1/freight/workflow",
        "/api/v1/freight/scenarios",
        "/api/v1/freight/radar/feed",
        ONLINE + "study",
        OPS + "reliability",
    ):
        yield path, None
    yield "/api/v1/freight/scenarios/" + scenario, None
    yield f"/api/orders/{order['order_id']}/inspect", None
    yield "/api/orders/inspect", {k: order[k] for k in ["order_id", *ALL_MODEL_FEATURES]}
    yield "/api/orders/upload", {"csv_text": "order_id,Sales\nTEST,100\n"}
    yield BATCH, {"batch_size": 30, "include_sensitivity": False}
    yield ONLINE + "replay", {"day_index": 5}
    yield "/api/v1/lcl/plan", schemas["LclPlanRequest"]["examples"][0]
    yield "/api/v1/lcl/compare-fcl", schemas["LclCompareFclRequest"]["examples"][0]
    yield "/api/v1/freight/radar/evaluate", schemas["RadarEvaluateRequest"]["example"]
    yield "/api/copilot/chat", {"message": LANGUAGES["en"], "provider": "offline"}
    for lang, message in LANGUAGES.items():
        yield CHAT, {"message": message, "language": lang, "provider": "offline"}
    yield OPS + "drift-check", {}
    if settings.raw_dataco_path.is_file():
        from src.reasoning.remediation import get_test_interior_days

        day = get_test_interior_days()[5]
        for family in ("dispatch", "stochastic", "remediation"):
            yield f"/api/{family}/{day}", None
        yield "/api/cvar-stress/simulate", None
        yield "/api/cvar-stress/simulate?mode=isolated", None


def run_case(client, path, body):
    response = client.get(path) if body is None else client.post(path, json=body)
    assert response.status_code == 200, (path, response.status_code, response.text[:100])
    assert "/Users/" not in response.text and "Traceback" not in response.text, path
    if path.endswith("/chat"):
        assert response.json()["provider_used"] == "offline_deterministic"
    return response


def failures(client):
    def safe(response, code):
        assert response.status_code == code and "detail" in response.json()
        assert "/Users/" not in response.text and "Traceback" not in response.text
        return code

    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(settings, "artifacts_dir", tmp):
            missing = safe(client.get("/api/orders"), 503)
            assert client.get(OPS + "reliability").json()["status"] == "degraded"
            assert client.get("/health").status_code == 200
            (Path(tmp) / "xgb_calibrated_bundle.joblib").write_bytes(b"broken")
            damaged = safe(client.get("/api/orders"), 503)
            assert not client.get("/health").json()["model_ready"]
            assert (
                client.get(OPS + "reliability").json()["capabilities"]["order_scoring"]
                == "unavailable"
            )
        db = Path(tmp) / "bad.db"
        db.write_bytes(b"not sqlite")
        with patch.object(settings, "sqlite_db_path", str(db)):
            corrupt = safe(client.get("/api/orders"), 503)
            safe(client.get("/api/metrics"), 503)
            safe(client.post(BATCH, json={}), 503)
            assert not client.get("/health").json()["db_ready"]
            assert client.get("/health").status_code == 200
            assert (
                client.get(OPS + "reliability").json()["capabilities"]["database"] == "unavailable"
            )
    invalid = {}
    for label, path, raw in [
        ("malformed", BATCH, "{"),
        ("budget", BATCH, '{"total_budget":-1}'),
        ("NaN", BATCH, '{"total_budget":NaN}'),
        ("Inf", BATCH, '{"total_budget":Infinity}'),
        ("policy", ONLINE + "replay", '{"policy":"bad"}'),
        ("index", ONLINE + "replay", '{"day_index":147}'),
        ("oversize", CHAT, json.dumps({"message": "a" * 2001})),
    ]:
        invalid[label] = safe(
            client.post(path, content=raw, headers={"content-type": "application/json"}), 422
        )
    with patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.UNKNOWN):
        result = run_case(client, BATCH, {"batch_size": 10}).json()
        assert result["status"] == "UNKNOWN" and result["cp_sat"] is None
        assert result["bang_for_buck_greedy"]["feasible"]
    with (
        patch.object(cp_model.CpSolver, "Solve", return_value=cp_model.UNKNOWN),
        patch.object(cp_model.CpSolver, "StatusName", return_value="TIME_LIMIT"),
    ):
        result = run_case(client, BATCH, {"batch_size": 10}).json()
        assert result["status"] == "TIME_LIMIT" and not result["allocations"]
    return {
        "missing_model": missing,
        "damaged_model": damaged,
        "corrupt_sqlite": corrupt,
        "health": 200,
        "invalid": invalid,
        "timeout": "UNKNOWN + feasible greedy / TIME_LIMIT + empty allocations",
    }


def measure(n=20):
    with offline() as client:
        spec = client.get("/openapi.json").json()
        latency = {}
        for path, body in cases(client):
            key = ("GET " if body is None else "POST ") + path
            if path == CHAT:
                key += " " + body["language"]
            if "/orders/" in path and path.endswith("/inspect") and body is None:
                key = "GET /api/orders/{order_id}/inspect"
            print(key, flush=True)
            warm = run_case(client, path, body)
            samples = []
            for _ in range(n):
                start = time.perf_counter()
                run_case(client, path, body)
                samples.append((time.perf_counter() - start) * 1000)
            latency[key] = {
                "status": warm.status_code,
                "p50_ms": round(float(np.percentile(samples, 50)), 3),
                "p95_ms": round(float(np.percentile(samples, 95)), 3),
            }
        stable = run_case(client, OPS + "drift-check", {}).json()
        shifted = run_case(
            client,
            OPS + "drift-check",
            {"reference": {"days": [0, 1, 2, 4] * 25}, "current": {"days": [8, None] * 50}},
        ).json()
        assert stable["level"] == "ok" and shifted["level"] == "critical"
        return {
            "utc": datetime.now(UTC).isoformat(),
            "iterations": n,
            "api_version": app.version,
            "data": client.get("/health").json()["data_source"],
            "latency": latency,
            "contract": contract(spec),
            "faults": failures(client),
            "socket_connect_calls": 0,
            "network_guard": {
                "intercepted": [
                    "socket.connect",
                    "socket.connect_ex",
                    "socket.getaddrinfo",
                    "socket.sendto",
                ],
                "calls": 0,
                "scope": "Python TestClient only; no OS network isolation or native-library tracing",
            },
            "live_csv_cases": settings.raw_dataco_path.is_file(),
            "timeout_method": "Mocked CP-SAT UNKNOWN and StatusName; no wall-clock timeout measurement",
            "drift": {"stable": stable, "shifted": shifted, "thresholds": LIMITS},
        }


def docker_checks():
    """Local checks only. Never start compose services from this benchmark."""

    def check(*args):
        try:
            result = subprocess.run(
                args, cwd=ROOT_DIR, capture_output=True, check=False, timeout=20
            )
            return "passed" if result.returncode == 0 else "failed"
        except (OSError, subprocess.TimeoutExpired):
            return "unavailable"

    daemon = check("docker", "info")
    missing_socket = not (Path.home() / ".colima/default/docker.sock").exists()
    config = check("docker", "compose", "config", "-q")
    backend = (ROOT_DIR / "Dockerfile.backend").read_text()
    ci = (ROOT_DIR / ".github/workflows/ci.yml").read_text()
    compose = (ROOT_DIR / "docker-compose.yml").read_text()
    assert "COPY . ." in backend and "/api/health" in compose and "libgomp1 curl" in backend
    for module in (
        "src.data.prepare_dataco",
        "src.ml.train",
        "src.reasoning.optimizer",
        "src.rag.index",
        "eval.eval_rag",
    ):
        assert (
            module in backend
            and module in ci
            and (ROOT_DIR / (module.replace(".", "/") + ".py")).is_file()
        )
    for path in (
        "src/ops",
        "src/api/ops_routes.py",
        "scripts/docker_entrypoint.sh",
        "docs/audit/v31_temporal_audit.json",
        "docs/audit/v32_online_allocation_study.json",
        "docs/audit/v33_multilingual_rag_eval.json",
        "data/sops",
        "frontend/package-lock.json",
        "Dockerfile.frontend",
        "nginx.conf",
    ):
        assert (ROOT_DIR / path).exists(), path
    return {
        "docker_info": daemon,
        "colima_default_socket": "missing" if missing_socket else "present",
        "compose_config": config,
        "entrypoint_syntax": check("bash", "-n", "scripts/docker_entrypoint.sh"),
        "build_inputs": "passed",
        "image_build": "not run",
        "container_probe": "not run",
        "compose_healthcheck": "HTTP liveness only; does not certify scoring readiness",
    }


def write_report(result):
    if OUTPUT.with_suffix(".json").exists():
        pinned = json.loads(OUTPUT.with_suffix(".json").read_text())["contract"]
        for operation, digest in pinned.items():
            if result["contract"].get(operation) != digest:
                raise ValueError(f"Review response contract change before refreshing: {operation}")
    docker = result["docker"]
    faults = result["faults"]
    shifted = result["drift"]["shifted"]["features"]["days"]
    rows = "\n".join(
        f"| {key} | {value['status']} | {value['p50_ms']:.3f} | {value['p95_ms']:.3f} |"
        for key, value in result["latency"].items()
    )
    report = f"""# V3.6 工程架构与可靠性审计

采样时间 {result["utc"]}。API {result["api_version"]}，数据来源 {result["data"]}。
在本地完成数据准备、训练与离线索引后运行 python -m eval.v36_reliability_benchmark。
本次基准使用单个进程的 FastAPI TestClient，未监听任何端口。

## 系统架构

~~~mermaid
flowchart LR
  UI[Web] --> N[Nginx] --> A[ASGI 请求校验与审计]
  T[TestClient] --> A
  A --> F[FastAPI]
  A --> J[JSON 日志与 512 条进程内记录]
  F --> R[风险与解释] --> X[XGBoost + SQLite]
  F --> P[批量优化与在线回放] --> C[CP-SAT / HiGHS / 贪心]
  F --> S[随机仿真与 CVaR] --> D[DataCo 与冻结审计]
  F --> B[多语言 Copilot] --> L[离线 SOP 检索与确定性回答]
  F --> H[LCL 与放舱雷达]
  F --> O[可靠性与漂移]
  O --> M[SHA-256 清单与 SQLite 只读探针]
  O --> I[PSI / 矩偏移 / 缺失与越界]
  O --> J
~~~

## 故障降级矩阵

| 场景 | 注入与观测 |
|---|---|
| 模型缺失 | 空产物目录，订单 HTTP {faults["missing_model"]}，面板 degraded，健康检查 200 |
| 模型破损 | 非空无有效摘要，订单 HTTP {faults["damaged_model"]}，健康检查 200 且 model_ready 为 false |
| SQLite 损坏 | 非数据库字节，订单、指标与优化 HTTP {faults["corrupt_sqlite"]}，数据库 unavailable，健康检查 200 |
| 非法输入 | {", ".join(f"{k} {v}" for k, v in faults["invalid"].items())} |
| 求解超时 | 模拟 CP-SAT UNKNOWN 与 StatusName，未测真实墙钟超时。{faults["timeout"]}。保留 UNKNOWN 与不可行的区别 |
| 离线 | 禁用 OpenAI 密钥，拦截 Python socket.connect、connect_ex、getaddrinfo 与 sendto，调用 {result["socket_connect_calls"]} 次，五种语言均使用确定性回答 |
| API 契约 | {len(result["contract"])} 个 OpenAPI 操作，JSON 固定各操作的状态码、媒体类型与递归响应 Schema 摘要，pytest 逐项比较 |

本次 TestClient 仅拦截表内 Python 调用，未使用操作系统级禁网或跟踪原生库。实时 CSV 场景执行状态为 {result["live_csv_cases"]}。缺少 CSV 时会跳过三个按日回放与两种仿真。契约检查范围限于声明的响应状态码、媒体类型和 Schema，动态业务语义由专项测试覆盖。

应用 INFO 审计使用路由模板和服务端请求标识。Uvicorn 与 Nginx 原始访问日志已禁用，未实测容器内输出。响应中断保留已发送状态码，另记 RESPONSE_INTERRUPTED。
训练和索引构建同时生成 .joblib.sha256。旧产物需重新构建，或从独立可信来源设置 RISK_MODEL_SHA256 与 TFIDF_MODEL_SHA256。环境固定摘要优先。本地摘要用于检测损坏，依赖可信构建与只读分发，无法抵御模型和摘要被同时篡改。
健康探针只验证完整性及已知加载故障，不会加载模型。risk_model 区分 verified、loaded 与 unavailable；评分实际可用性由订单请求验证。

## 延迟

每项预热一次，串行测量 {result["iterations"]} 次。计时包括客户端、应用和响应检查，排除网络、浏览器和冷启动。
批优化使用 30 单且关闭敏感性分析，在线回放使用 day_index=5。实时历史回放及两种 CVaR 仿真需要本地 DataCo CSV。

| 方法与路径 | HTTP | p50 ms | p95 ms |
|---|---:|---:|---:|
{rows}

## 漂移自检

稳定样本等级 {result["drift"]["stable"]["level"]}，偏移样本等级 {shifted["level"]}，PSI {shifted["psi"]:.4f}，
缺失率增加 {shifted["missing_delta"]:.0%}，有效观测越界比例 {shifted["out_of_range"]:.0%}。
参考分位数分箱，频率加 1e-6 平滑。均值与标准差变化以参考标准差为单位。JSON 提供告警阈值，属于工程经验值。

## Docker

Colima 默认 socket 为 {docker["colima_default_socket"]}。docker info 为 {docker["docker_info"]}，docker compose config -q 为 {docker["compose_config"]}，
入口脚本语法为 {docker["entrypoint_syntax"]}，构建输入检查为 {docker["build_inputs"]}。
镜像构建 {docker["image_build"]}，容器健康探针 {docker["container_probe"]}。静态核验无法证明容器可启动。Compose 的 /api/health 仅检查 HTTP 存活，不能证明模型或 SQLite 已就绪。
后端 COPY . . 包含 src、eval、SOP 和审计目录。构建阶段生成数据库、模型与索引，入口脚本为新卷播种。
.dockerignore 排除了本机生成的数据库、模型、索引和处理数据。data/raw 仍在构建上下文中，构建时仅应放入可分发 CSV。前端使用独立 Dockerfile 和 Nginx。
CI 后端执行相同的五个准备模块，前端使用锁文件构建。当前基线未包含并行 V3.5 的新增文件。
"""
    OUTPUT.with_suffix(".json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    )
    OUTPUT.with_suffix(".md").write_text(report)


if __name__ == "__main__":
    status = docker_checks()
    write_report({**measure(), "docker": status})
