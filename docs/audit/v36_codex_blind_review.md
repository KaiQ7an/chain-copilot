# V3.6 工程可靠性独立盲审与复签

**最终裁决 APPROVED** · 2026-12-30 · 基线 `0a49f10`。上轮 3 项 P1 和 4 项 P2 已按原复现条件闭环。无 CSV 的 CI 流程可生成并验证两份模型摘要。**旧部署不能只更新代码而沿用无摘要的模型**，切换前须按下文迁移。该行为符合交付说明中明确的完整性要求。

## 七项复核

下表测试行号对应 tests/test_v36_engineering_reliability.py。

|原发现|复核结果与依据|
|---|---|
|P1 访问日志|通过。入口脚本第 18 行加 --no-access-log，nginx.conf 第 5 行关闭访问日志。src/ops/structured_logging.py 的 configure_logging 过滤 Uvicorn 访问日志、异常堆栈和 HTTPX 请求行。测试 290–307 验证日志与捕获流。|
|P1 异常和路径回显|通过。src/api/main.py:732、814、920、955 返回固定错误，263–276 调用 src/ops/public_reports.py 的递归投影，resolved_path 仅保留逻辑文件名。测试 327–351 复验嵌套路径与虚构凭据。词表外的重建报告文本可能被遮盖。|
|P1 损坏模型误报|通过。src/ml/predict.py:61–64、228–259 先验证快照再加载，订单缓存先核验摘要。测试 227–286 覆盖冷、热缓存、保留 mtime 的损坏、已验证但格式不兼容的模型。摘要不符时未调用 joblib.load，健康 200 且 model_ready=false，订单与指标 503。verified 表示字节匹配，加载成功才标为 loaded。|
|P2 缺失率阈值|通过。src/ops/drift_monitor.py 用整数交叉乘积求差后再相除，空样本显式 ValueError。测试 209–224 覆盖正负 5 和 20 个百分点。|
|P2 响应中断|通过。中间件保留已经发出的状态，登记 interrupted、degraded_mode 和 RESPONSE_INTERRUPTED。测试 310–324 复验嵌套异常，无第二次响应或原始异常输出。|
|P2 422 键名回显|通过。validation_error 仅保留已知顶层参数和数字位置，未知键脱敏。测试 354–365 覆盖额外字段与嵌套键。|
|P2 离线与容器证据|通过。eval/v36_reliability_benchmark.py:38–58 增测 getaddrinfo 和 sendto。报告明确原生库及系统级禁网未验证、超时为模拟、无 CSV 跳过部分回放、Compose 仅检查存活。复跑 compose config --quiet 与入口脚本 bash -n 成功。|

## 无 CSV 的 CI 与旧部署迁移

在临时副本用 Git 跟踪文件和未忽略交付文件重建工作区，初始无 data/raw、数据库、模型或摘要。采用现有 Python 3.11 环境，无密钥、离线模式，清除模型固定摘要和公开 CSV 环境变量。按 .github/workflows/ci.yml 顺序执行 Ruff、prepare_dataco、train、optimizer、rag.index --force-local、eval.eval_rag、全量 pytest。日志确认生成同 Schema 的合成数据。五步均成功，Ruff 通过，**346 passed、34 skipped、0 failed、1260 warnings**。取消离线提供商环境覆盖后，V3.6 专项 **43/43** 通过。此次为本地 CI 流程复现，未重新同步依赖或运行 GitHub 托管 Linux 作业，也未复跑作者的真实数据 380 项。

src/ml/train.py:297 和 src/rag/index.py:153、163 在消费模型前生成摘要。实测两份摘要均匹配实际文件。Docker 构建排除宿主机模型及摘要，在镜像内执行同一训练和索引流程。Compose 默认仅持久化 SQLite 与 Chroma 子目录。未验证镜像启动和容器日志。原工作区已跟踪的审计 JSON 与基线无差异。

用同批合成模型在独立目录模拟只存放两份旧 .joblib 的部署，SQLite 正常。

|部署状态|健康 HTTP / model_ready|订单 HTTP|风险模型状态|
|---|---|---|---|
|无摘要、无固定值|200 / false|503|unavailable|
|提供两份正确的进程环境固定值|200 / true|200|loaded|
|改用错误固定值，已热加载|200 / false|503|unavailable|

升级前先用可信流水线重建并成对发布模型与 .joblib.sha256，或通过独立可信渠道向服务进程注入 `RISK_MODEL_SHA256` 和 `TFIDF_MODEL_SHA256`。src/ops/model_registry.py:22–40 直接读取 os.environ，环境固定值优先，不能仅依赖应用读取本地 .env。旧 TF-IDF 缺摘要时该检索通道停用，其余通道可继续服务。切换时先验证实际订单评分与检索，不能只看健康 HTTP 200。勿在读取端自动信任本地旧文件生成摘要。能同时改写模型和本地摘要的主体仍需靠只读分发或独立固定值约束。

---

## 上轮记录（历史快照，以下行号和待修复判断已由本次复签取代）

**初审要求修改** · 2026-12-30 · 基线 `0a49f10` · P0 0 项，P1 3 项，P2 4 项。

审查对象为同级 `v36-eng-reliability` 工作区未提交的交付。所有动态探针和测试均在临时副本执行，用现有 Python 3.11 环境和 TestClient，不监听端口。复核时逐字节比对了副本与原始核心文件。以下行号属于本次快照。所有示例凭据均为虚构标记。未观察到真实凭据泄露。部分问题继承自原部署或业务路由，V3.6 的应用层保护未覆盖这些边界。

### P1 · 合入前修复

1. **访问日志仍含原始查询串，应用审计日志白名单无法覆盖。** `scripts/docker_entrypoint.sh:18` 默认启用 Uvicorn 访问日志，`nginx.conf:1–17` 未配置脱敏访问日志。`tests/test_v36_engineering_reliability.py:110–123` 只筛选应用审计 logger。离线调用已安装 Uvicorn 的 `get_path_with_query_string({"raw_path":b"/health","query_string":b"token=FAKE"})` 返回 `/health?token=FAKE`，`uvicorn/protocols/http/h11_impl.py:494–498` 将其传给访问 logger。Nginx 仅静态检查。关闭原始访问日志或配置安全格式，显式启用应用 INFO 审计输出，验收时检查所有服务输出和参数化路径，不能只断言环形缓冲区。
2. **异常及审计文件可直接向客户端回显敏感信息。** `src/api/main.py:728,810,916,951` 将 ValueError 文本交给 HTTPException，绕过 `src/ops/structured_logging.py:88–103`。隔离注入 `src.reasoning.dispatch.compare` 抛出 `ValueError("/data/private token=FAKE")` 后，GET `/api/dispatch/abc` 返回 422，detail 原样包含该字符串。`src/api/main.py:256–268` 仅处理部分顶层路径。模拟 `src.reasoning.provenance.load_audit_artifact` 返回外部路径 `/Volumes/private/f.json` 与嵌套字段 `nested.source=/Users/private`，GET `/api/validation/summary` 原样返回两者。实际加载器 `src/reasoning/provenance.py:159–168,188–194` 接受外部 rebuilt 目录并浅复制内容。改用公开错误枚举、固定逻辑文件名和可公开字段投影，补测外部目录及嵌套字段。默认冻结报告抽查未见上述路径。
3. **模型损坏时就绪状态误报。** `src/ops/model_registry.py:31–42` 只验证非空可哈希，`src/api/ops_routes.py:97–111` 据此宣布 scoring ready，`src/api/main.py:359` 只检查存在。冷进程在副本将模型替换为七字节 `b"broken"`，SQLite 正常，GET `/api/v1/ops/reliability` 返回 `order_scoring=ready`，随后 GET `/api/orders` 返回 500。热进程先访问指标再替换模型，订单仍返回 200，见 `src/ml/predict.py:222–223` 无参数缓存。区分文件存在、可信版本校验、实际已加载版本和预测就绪状态。对损坏模型统一降级并返回安全的 503，避免为探测加载未知来源的序列化对象。

### P2 · 边界与验收缺口

1. **缺失率阈值误判及空样本异常。** `src/ops/drift_monitor.py:35–42,49–52`，调用 `check_drift({"x":[1]*9+[None]}, {"x":[1]*17+[None]*3})` 得到 0.04999999999999999，等级 ok。数学差值为 0.05，按含等号的告警规则应为 warning。用整数比例交叉相乘或明确浮点容差，覆盖正负两个方向及两个阈值。直接调用参考 [1]、当前 [] 抛 ZeroDivisionError，API 在 `src/api/ops_routes.py:18–21` 已拦截。建议核心函数也显式拒绝空输入。
2. **响应开始后的嵌套异常仍向上抛出并被记录为成功。** `src/ops/structured_logging.py:81–92,105–120`。用最小 ASGI 下游先发送 200 response.start，再抛 `ExceptionGroup("outer",[OSError("/Users/FAKE")])`，异常原文传出，环形记录显示 200、degraded_mode=false、error_code=null。Uvicorn h11 实现第 429–430 行使用 exc_info 记录堆栈。这是中间件级复现，未在现有普通 JSON 路由观察到流式故障。保留已经发送的线上状态码，另记中断标志与安全错误码，在服务日志出口过滤异常链并安全终止传输。
3. **422 位置字段回显任意键名。** `src/ops/structured_logging.py:39–44` 只过滤带斜杠的键。POST `/api/v1/ops/drift-check` 发送 `{"token=FAKE":1}`，响应 loc 为 `["body","token=FAKE"]`。这是请求方自身输入的回显，未发现其进入环形日志。只保留已知 Schema 字段和索引，其他位置统一替代。
4. **离线断言范围与容器就绪证据有限。** `eval/v36_reliability_benchmark.py:38–53,123–130,177–186,238–280` 仅拦截 Python connect/connect_ex，未覆盖 DNS、UDP 和原生库，缺少 CSV 时跳过部分路径。超时是模拟 UNKNOWN 与替换 StatusName，不能证明实际墙钟超时行为。建议在禁网环境补测并明确统计范围。`docker-compose.yml:22–26` 仅检查 HTTP 成功，损坏 SQLite 时健康接口仍 200，故只能证明存活。若依赖服务要求评分就绪，应另设 readiness 探针。

### 已通过或已核实

- **隔离复跑**。在副本执行 `python -m pytest -q tests/test_v36_engineering_reliability.py --tb=short`，29 passed in 11.04s。运行 `ruff check` 全绿。没有改动原 V3.6 工作区或 V3.5 源码。
- **PSI**。`src/ops/drift_monitor.py:16–28` 的 Σ(q−p)ln(q/p) 正确，参考十分位去重，频率平滑 (f+10⁻⁶)/(1+K·10⁻⁶) 正规化正确。常数列以 nextafter 隔开，单值 1→2 时 PSI 27.63094，参考标准差下限使均值偏移达 10¹²，应视为小样本敏感性。核心 check_drift 过滤非有限值，全缺失当前样本为 critical，参考全缺失拒绝。HTTP 非有限数字拒绝，null 表示缺失。PSI 0.10/0.25、均值 0.5/1、标准差 0.25/0.5、缺失和越界 0.05/0.20 为经验阈值，不代表统计显著性。
- **正常审计边界**。请求前注入嵌套 ExceptionGroup，带查询 token 和伪造 X-Request-ID，得到通用 500、服务端随机 ID、路由模板与降级标志，响应和应用审计无异常原文。专项测试还覆盖 Authorization、SQLite 错误、缺模型、非法输入、五语离线及贪心回退。
- **契约与冻结文件**。从 `git archive 0a49f10 src` 独立生成基线 OpenAPI，使用 `eval/v36_reliability_benchmark.py:56–84` 比较，原 29 项响应摘要均在新 31 项中且一致。这只覆盖状态码、媒体类型及递归响应 Schema，不覆盖请求约束或动态 JSON 语义。基线至工作区已有跟踪文件仅 .dockerignore 和 src/api/main.py 变化，docs/audit 与 artifacts 无已跟踪 JSON 差异。
- **Docker**。仅 .dockerignore 第 18–26 行新增数据库、处理数据、索引、模型与环境文件排除，Dockerfile 和 Compose 没有改动。后端 Dockerfile.backend:14–23 仍 COPY 整个上下文并构建运行数据，data/raw 未排除，本地 CSV 会进入镜像，应限定为可分发数据。Compose 配置和入口脚本语法通过。docker info 返回 1，未构建镜像或启动服务，无法确认容器启动、卷播种及运行时日志。未接触本机 5173/8000。
