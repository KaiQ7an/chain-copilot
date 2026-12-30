# V3.6 工程架构与可靠性审计

采样时间 2026-12-30T02:33:45.067568+00:00。API 3.0.0，数据来源 kaggle_dataco_real_csv。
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
| 模型缺失 | 空产物目录，订单 HTTP 503，面板 degraded，健康检查 200 |
| 模型破损 | 非空无有效摘要，订单 HTTP 503，健康检查 200 且 model_ready 为 false |
| SQLite 损坏 | 非数据库字节，订单、指标与优化 HTTP 503，数据库 unavailable，健康检查 200 |
| 非法输入 | malformed 422, budget 422, NaN 422, Inf 422, policy 422, index 422, oversize 422 |
| 求解超时 | 模拟 CP-SAT UNKNOWN 与 StatusName，未测真实墙钟超时。UNKNOWN + feasible greedy / TIME_LIMIT + empty allocations。保留 UNKNOWN 与不可行的区别 |
| 离线 | 禁用 OpenAI 密钥，拦截 Python socket.connect、connect_ex、getaddrinfo 与 sendto，调用 0 次，五种语言均使用确定性回答 |
| API 契约 | 31 个 OpenAPI 操作，JSON 固定各操作的状态码、媒体类型与递归响应 Schema 摘要，pytest 逐项比较 |

本次 TestClient 仅拦截表内 Python 调用，未使用操作系统级禁网或跟踪原生库。实时 CSV 场景执行状态为 True。缺少 CSV 时会跳过三个按日回放与两种仿真。契约检查范围限于声明的响应状态码、媒体类型和 Schema，动态业务语义由专项测试覆盖。

应用 INFO 审计使用路由模板和服务端请求标识。Uvicorn 与 Nginx 原始访问日志已禁用，未实测容器内输出。响应中断保留已发送状态码，另记 RESPONSE_INTERRUPTED。
训练和索引构建同时生成 .joblib.sha256。旧产物需重新构建，或从独立可信来源设置 RISK_MODEL_SHA256 与 TFIDF_MODEL_SHA256。环境固定摘要优先。本地摘要用于检测损坏，依赖可信构建与只读分发，无法抵御模型和摘要被同时篡改。
健康探针只验证完整性及已知加载故障，不会加载模型。risk_model 区分 verified、loaded 与 unavailable；评分实际可用性由订单请求验证。

## 延迟

每项预热一次，串行测量 20 次。计时包括客户端、应用和响应检查，排除网络、浏览器和冷启动。
批优化使用 30 单且关闭敏感性分析，在线回放使用 day_index=5。实时历史回放及两种 CVaR 仿真需要本地 DataCo CSV。

| 方法与路径 | HTTP | p50 ms | p95 ms |
|---|---:|---:|---:|
| GET /health | 200 | 1.274 | 1.416 |
| GET /api/health | 200 | 1.248 | 1.327 |
| GET /api/metrics | 200 | 2.089 | 2.163 |
| GET /api/orders | 200 | 1.207 | 1.268 |
| GET /api/orders/template | 200 | 1.374 | 1.431 |
| GET /api/cvar-isolation/summary | 200 | 1.331 | 1.403 |
| GET /api/cvar-stress/summary | 200 | 1.462 | 1.516 |
| GET /api/validation/summary | 200 | 2.389 | 2.414 |
| GET /api/stochastic/summary | 200 | 1.185 | 1.247 |
| GET /api/remediation/summary | 200 | 4.681 | 7.570 |
| GET /api/v1/lcl/presets | 200 | 0.731 | 0.794 |
| GET /api/v1/freight/workflow | 200 | 0.713 | 0.784 |
| GET /api/v1/freight/scenarios | 200 | 0.849 | 0.914 |
| GET /api/v1/freight/radar/feed | 200 | 0.937 | 1.003 |
| GET /api/v1/online-decision/study | 200 | 23.107 | 23.985 |
| GET /api/v1/ops/reliability | 200 | 2.629 | 3.052 |
| GET /api/v1/freight/scenarios/scenario_01_capacity_shortage | 200 | 0.758 | 0.843 |
| GET /api/orders/{order_id}/inspect | 200 | 17.493 | 18.097 |
| POST /api/orders/inspect | 200 | 18.420 | 20.117 |
| POST /api/orders/upload | 200 | 8.212 | 8.847 |
| POST /api/optimize/batch | 200 | 16.510 | 18.059 |
| POST /api/v1/online-decision/replay | 200 | 101.998 | 107.776 |
| POST /api/v1/lcl/plan | 200 | 3.718 | 4.131 |
| POST /api/v1/lcl/compare-fcl | 200 | 1.845 | 2.241 |
| POST /api/v1/freight/radar/evaluate | 200 | 0.858 | 1.036 |
| POST /api/copilot/chat | 200 | 43.678 | 45.844 |
| POST /api/v1/copilot/chat en | 200 | 43.289 | 44.275 |
| POST /api/v1/copilot/chat zh-CN | 200 | 43.617 | 45.031 |
| POST /api/v1/copilot/chat zh-TW | 200 | 46.311 | 46.910 |
| POST /api/v1/copilot/chat ja | 200 | 43.103 | 43.538 |
| POST /api/v1/copilot/chat es | 200 | 43.921 | 45.046 |
| POST /api/v1/ops/drift-check | 200 | 1.022 | 1.557 |
| GET /api/dispatch/2017-09-11 | 200 | 19.500 | 20.168 |
| GET /api/stochastic/2017-09-11 | 200 | 17.478 | 18.259 |
| GET /api/remediation/2017-09-11 | 200 | 11.460 | 77.960 |
| GET /api/cvar-stress/simulate | 200 | 953.768 | 1014.836 |
| GET /api/cvar-stress/simulate?mode=isolated | 200 | 997.132 | 1036.495 |

## 漂移自检

稳定样本等级 ok，偏移样本等级 critical，PSI 10.3616，
缺失率增加 50%，有效观测越界比例 100%。
参考分位数分箱，频率加 1e-6 平滑。均值与标准差变化以参考标准差为单位。JSON 提供告警阈值，属于工程经验值。

## Docker

Colima 默认 socket 为 missing。docker info 为 failed，docker compose config -q 为 passed，
入口脚本语法为 passed，构建输入检查为 passed。
镜像构建 not run，容器健康探针 not run。静态核验无法证明容器可启动。Compose 的 /api/health 仅检查 HTTP 存活，不能证明模型或 SQLite 已就绪。
后端 COPY . . 包含 src、eval、SOP 和审计目录。构建阶段生成数据库、模型与索引，入口脚本为新卷播种。
.dockerignore 排除了本机生成的数据库、模型、索引和处理数据。data/raw 仍在构建上下文中，构建时仅应放入可分发 CSV。前端使用独立 Dockerfile 和 Nginx。
CI 后端执行相同的五个准备模块，前端使用锁文件构建。当前基线未包含并行 V3.5 的新增文件。
