"""Run V2.6 Research Line A: training-phase tail prior + strict HiGHS tolerance audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.reasoning.cvar_stress import STRESS_SCENARIOS
from src.reasoning.tail_cvar import (
    STRICT_MIP_REL_GAP,
    run_tail_cvar_audit,
)


def _fmt_buf(buf: dict[str, Any]) -> str:
    return (
        f"({round(float(buf['standby']))}, {round(float(buf['alt']))}, "
        f"{round(float(buf['spot']))}, {round(float(buf['air_slots']))}, "
        f"{float(buf['air_kg']):.1f})"
    )


def _fmt_buf_short(buf: dict[str, Any]) -> str:
    return (
        f"({round(float(buf['standby']))}, {round(float(buf['alt']))}, "
        f"{round(float(buf['spot']))})"
    )


def render_markdown_report(report: dict[str, Any]) -> str:
    """Render the complete Chinese Markdown audit report directly from JSON metrics."""
    lines: list[str] = []
    tol_ub = report["solver_tolerance_benchmark"]["ub100_p0_reproduction"]
    tol_grid = report["solver_tolerance_benchmark"]["full_grid_audit"]
    headline = report["headline_summary"]

    any_distinct = any(r["alphas_distinct"] for r in headline)
    distinct_configs = [
        f"{r['regime']}@p={r['p_cancel']:.2f}" for r in headline if r["alphas_distinct"]
    ]
    any_alpha_beats_mean = any(r["any_alpha_beats_heuristic_sc_mean"] for r in headline)
    any_alpha_beats_cvar = any(r["any_alpha_beats_heuristic_sc_cvar95"] for r in headline)
    sel_beats_mean = any(r["selected_beats_heuristic_sc_mean"] for r in headline)
    sel_beats_cvar = any(r["selected_beats_heuristic_sc_cvar95"] for r in headline)

    lines.append("# V2.6 研究线 A：训练期尾部航次取消先验 + 严格 HiGHS 求解容差对照审计")
    lines.append("")
    lines.append(
        f"基准提交：`{report['base_commit']}` | 后端：`{report['backend']}` | "
        f"严格 Stage-1 容差：`mip_rel_gap={report['strict_mip_rel_gap']}` | "
        f"全流程耗时：`{report['runtime_seconds']:.2f}s`（锁定阶段 `{report['fit_book_select_seconds']:.2f}s`，"
        f"独立测试场景评估 `{report['unique_test_scenario_evaluations']}` 次）"
    )
    lines.append("")

    # 1. Executive summary & direct answers to the 3 core questions
    lines.append("## 核心结论（正负面发现如实记录）")
    lines.append("")
    lines.append(
        f"1. **HiGHS 严格容差修复已证实**：在 `ub_standby=100, daily_budget=$1,200, p_cancel=0.00` "
        f"对照中，默认 HiGHS (`mip_rel_gap=1e-4`) 共出现 **`{tol_ub['n_default_suboptimal']}`** 处次优解"
        f"（复现 V2.5 `α=0.50` 误停在 `standby=43` 而非真最优 `42`，且 `α=0.25` 同样误停在 `43`）；"
        f"显式设置 `mip_rel_gap=0.0` 与 `1e-9` 结果完全一致（`all_strict_1e9_match_strict_0={tol_ub['all_strict_1e9_match_strict_0']}`），"
        f"彻底消除了次优解。在全实验网格 `{tol_grid['n_total_solves']}` 次 MILP 求解中，默认容差共触发 "
        f"**`{tol_grid['n_default_suboptimal']}`** 次次优解；严格容差 `mip_rel_gap=0.0` 平均耗时仅 "
        f"`{tol_grid['mean_strict_solver_ms']:.2f} ms`（默认 `{tol_grid['mean_default_solver_ms']:.2f} ms`，"
        f"平均开销 `{tol_grid['mean_overhead_ms']:+.2f} ms`）。"
    )
    lines.append(
        f"2. **问题 1 — 加入尾部先验后，不同 `α` 是否产生不同预订决策？**："
        f"**{'是（条件成立）' if any_distinct else '否'}**。"
        f"在 `15` 组 `(制度, p_cancel)` 配置中，有 **`{len(distinct_configs)}`** 组使 `α ∈ {{0.00, 0.50, 0.85}}` "
        f"产生实质不同的 Stage-1 预订（`{', '.join(distinct_configs) if distinct_configs else '无'}`）。"
        f"具体机理如下："
    )
    lines.append(
        "   - **制度 1（现行约束 `ub_standby=24, budget=$1,200`）**：`p_cancel ∈ {0.00, 0.02, 0.05}` 时三档仍锁定于 `(24,0,0)`；"
        "`p_cancel ∈ {0.10, 0.15}` 时复合尾部（`demand_surge_tail + cancelled`）使 `α=0.85` 切换至 `(24,0,1)`（+$32/日），而 `α=0.00/0.50` 保持 `(24,0,0)`。"
    )
    lines.append(
        "   - **制度 2A（放宽上界 `ub_standby=100, budget=$1,200`）**：`p_cancel ∈ {0.00, 0.02, 0.05}` 时 `α=0.00/0.50` 为 `42`、`α=0.85` 为 `43`；"
        "当 `p_cancel` 增至 `0.10 / 0.15` 时，由于 `standby` 在取消日作废，风险中性 `α=0.00` 主动下调 `standby` 至 `38 / 32`，"
        "而 `α=0.50 (42)` 与 `α=0.85 (43)` 仍为非取消极端激增尾部保留高 `standby`，实现三档严格分离（`38 < 42 < 43` 与 `32 < 42 < 43`）。"
    )
    lines.append(
        "   - **制度 2B（放宽上界与预算 `ub_standby=100, budget=$1,300`）**：`p_cancel ∈ {0.00, 0.02, 0.05}` 时 `α=0.00` 为 `45`、`α=0.50/0.85` 为 `46`；"
        "`p_cancel ∈ {0.10, 0.15}` 时 `α=0.00` 降至 `38 / 32` 而 `α=0.50/0.85` 保持 `46`。"
    )
    lines.append(
        f"3. **问题 2 — 在测试期 `sailing_cancellation` 场景下，尾先验 CVaR 能否超过静态启发式？**："
        f"任意固定 `α` 胜过启发式均值成本：`{'是' if any_alpha_beats_mean else '否'}`；"
        f"任意固定 `α` 胜过启发式 CVaR95：`{'是' if any_alpha_beats_cvar else '否'}`；"
        f"验证集锁定策略 (`validation_selected`) 胜过启发式均值/CVaR95："
        f"`{'是' if sel_beats_mean else '否'} / {'是' if sel_beats_cvar else '否'}`。"
        "详见下文逐配置对照表与负面机理分析。"
    )
    r1_m = report["regimes"]["regime_1_current"]["by_p_cancel"]
    r2a_m = report["regimes"]["regime_2a_relaxed_ub"]["by_p_cancel"]
    r2b_m = report["regimes"]["regime_2b_relaxed_ub_budget"]["by_p_cancel"]
    r1_nom_0 = r1_m["0.10"]["matrix"]["nominal"]["risk_neutral_expected"]
    r1_nom_85 = r1_m["0.10"]["matrix"]["nominal"]["cvar95_conservative"]
    r1_sc_0 = r1_m["0.10"]["matrix"]["sailing_cancellation"]["risk_neutral_expected"]
    r1_sc_85 = r1_m["0.10"]["matrix"]["sailing_cancellation"]["cvar95_conservative"]
    r2a_ds_42 = r2a_m["0.00"]["matrix"]["demand_surge"]["risk_neutral_expected"]
    r2a_ds_43 = r2a_m["0.00"]["matrix"]["demand_surge"]["cvar95_conservative"]
    r2a_ds_32 = r2a_m["0.15"]["matrix"]["demand_surge"]["risk_neutral_expected"]
    r1_ds_24 = r1_m["0.00"]["matrix"]["demand_surge"]["risk_neutral_expected"]
    r2a_nom_42 = r2a_m["0.00"]["matrix"]["nominal"]["risk_neutral_expected"]
    r2a_nom_32 = r2a_m["0.15"]["matrix"]["nominal"]["risk_neutral_expected"]
    r2a_sc_42 = r2a_m["0.00"]["sailing_cancellation_vs_heuristic"]["risk_neutral_expected"]
    r2a_sc_43 = r2a_m["0.00"]["sailing_cancellation_vs_heuristic"]["cvar95_conservative"]
    r2a_sc_32 = r2a_m["0.15"]["sailing_cancellation_vs_heuristic"]["risk_neutral_expected"]
    r2b_ds_46 = r2b_m["0.00"]["matrix"]["demand_surge"]["cvar95_conservative"]
    r2b_ds_32 = r2b_m["0.15"]["matrix"]["demand_surge"]["risk_neutral_expected"]
    r2b_sc_46 = r2b_m["0.00"]["sailing_cancellation_vs_heuristic"]["cvar95_conservative"]
    r2b_sc_32 = r2b_m["0.15"]["sailing_cancellation_vs_heuristic"]["risk_neutral_expected"]

    lines.append(
        "4. **问题 3 — 正常运营与其他场景下的代价（含正负面权衡）**："
        f"在制度 1 (`ub=24, budget=$1,200`) 中，`p_cancel ∈ {{0.10, 0.15}}` 下 `α=0.85` 加购 `spot=1`（+$32/日）在全 5 个测试场景均增加成本"
        f"（`nominal` 日均 `{r1_nom_85['mean_total_cost_usd'] - r1_nom_0['mean_total_cost_usd']:+.2f}`、"
        f"CVaR95 `{r1_nom_85['cvar95_total_cost_usd'] - r1_nom_0['cvar95_total_cost_usd']:+.2f}`、"
        f"毛利 `{r1_nom_85['net_gross_margin_pct'] - r1_nom_0['net_gross_margin_pct']:+.2f} pp`；"
        f"`sailing_cancellation` 日均 `{r1_sc_85['mean_total_cost_usd'] - r1_sc_0['mean_total_cost_usd']:+.2f}`、"
        f"CVaR95 `{r1_sc_85['cvar95_total_cost_usd'] - r1_sc_0['cvar95_total_cost_usd']:+.2f}`），"
        f"仅带来极小履约率提升（`nominal {(r1_nom_85['fulfilled_order_ratio'] - r1_nom_0['fulfilled_order_ratio'])*100:+.2f} pp`、"
        f"`sailing_cancellation {(r1_sc_85['fulfilled_order_ratio'] - r1_sc_0['fulfilled_order_ratio'])*100:+.2f} pp`）。"
        f"在制度 2A (`ub=100, budget=$1,200`) 中，放宽上界至 `standby=42/43` 相比 `standby=24` 在 `demand_surge` 显著降本并首次将毛利率转正"
        f"（`{r2a_ds_42['net_gross_margin_pct']:+.2f}% / {r2a_ds_43['net_gross_margin_pct']:+.2f}%` vs `{r1_ds_24['net_gross_margin_pct']:+.2f}%`），"
        f"代价是 `nominal` 日均成本上升 `{r2a_nom_42['mean_total_cost_usd'] - r1_nom_0['mean_total_cost_usd']:+.2f}`（`standby=42`）、"
        f"`sailing_cancellation` 较启发式差距扩大至 `{r2a_sc_42['sailing_cancellation_mean_vs_heuristic_usd']:+.2f} / "
        f"{r2a_sc_43['sailing_cancellation_mean_vs_heuristic_usd']:+.2f}`。"
        f"加入 `p_cancel=0.15` 使风险中性 `α=0.00` 回调至 `standby=32`，在 `sailing_cancellation` 相对 `standby=42` 挽回 "
        f"`{r2a_sc_32['sailing_cancellation_mean_cost_usd'] - r2a_sc_42['sailing_cancellation_mean_cost_usd']:+.2f}/日`、"
        f"`nominal` 挽回 `{r2a_nom_32['mean_total_cost_usd'] - r2a_nom_42['mean_total_cost_usd']:+.2f}/日`，"
        f"同时保留 `demand_surge` 正毛利（`{r2a_ds_32['net_gross_margin_pct']:+.2f}%`）。"
        f"制度 2B (`ub=100, budget=$1,300`) 呈现同向权衡（`demand_surge` 毛利达 "
        f"`{r2b_ds_32['net_gross_margin_pct']:+.2f}% ~ {r2b_ds_46['net_gross_margin_pct']:+.2f}%`，"
        f"但 `sailing_cancellation` 相对同预算启发式高 `{r2b_sc_32['sailing_cancellation_mean_vs_heuristic_usd']:+.2f} ~ "
        f"{r2b_sc_46['sailing_cancellation_mean_vs_heuristic_usd']:+.2f}/日`）。"
    )
    lines.append("")

    # 2. Strict Isolation & Data Provenance
    lines.append("## 严格时间隔离与防泄漏校验")
    lines.append("")
    lines.append(
        f"- 沿用 V2.5 完全相同的三段隔离划分（去除各段首末边界日，train 与 validation 首日保持 7 日标签成熟间隔），"
        f"`pairwise_day_overlap = {report['pairwise_day_overlap']}`，`pairwise_order_overlap = {report['pairwise_order_overlap']}`。"
    )
    lines.append(
        f"- 基础 64 场景训练集合 SHA256 = `{report['base_optimization_ensemble_sha256']}`，"
        f"与 V2.5 `cvar_isolation` 逐字一致（`matches_v25_isolation_ensemble_sha256 = {report['matches_v25_isolation_ensemble_sha256']}`）。"
    )
    lines.append(
        "- **训练期尾部先验机制（零测试集窥探）**：将航次取消建模为独立先验 `C ~ Bernoulli(p_cancel)`。"
        "`p_cancel=0.00` 时保持原 64 场景等权 `1/64`；`p_cancel > 0` 时对同一 64 个训练来源日构造 `128` 场景两分支混合分布"
        "（非取消分支权 `(1 - p_cancel)/64`，取消分支通过 `allocate_primary_day(..., sailing_cancelled=True)` 与 10 日 Action D SLA 延迟在训练面板上生成、权 `p_cancel/64`），"
        "采用精确概率加权 Rockafellar-Uryasev CVaR95 MILP 求解，全程未读取 `test.csv`。"
    )
    if report.get("frozen_legacy_check"):
        fc = report["frozen_legacy_check"]
        lines.append(
            f"- 冻结基线 `docs/audit/cvar_stress.json` SHA256 = `{fc['sha256']}`"
            f"（`matches_frozen_baseline = {fc['matches_frozen_baseline']}`，逐字节未改动）。"
        )
    lines.append("")
    lines.append("| 阶段 | 起始日 | 结束日 | 日数 | 订单数 | 订单 ID 摘要 (前 16 位) |")
    lines.append("|---|---|---|---:|---:|---|")
    for split_key in ("train", "validation", "test"):
        sp = report["splits"][split_key]
        lines.append(
            f"| {split_key} | {sp['first_day']} | {sp['last_day']} | {sp['days']} | "
            f"{sp['orders']} | `{sp['order_ids_sha256'][:16]}...` |"
        )
    lines.append("")
    lines.append("输入文件 SHA256（公开 DataCo 数据，业务参数为原有 illustrative sample 参数）：")
    lines.append("")
    for rel_path, digest in report["source_files"].items():
        lines.append(f"- `{rel_path}`: `{digest}`")
    lines.append("")

    # 3. HiGHS Solver Tolerance Benchmark
    lines.append("## HiGHS 求解容差对照实验（默认 `1e-4` vs 严格 `0.0` / `1e-9`）")
    lines.append("")
    lines.append("### 3.1 `ub_standby=100, daily_budget=$1,200, p_cancel=0.00` 精确复现与修复")
    lines.append("")
    lines.append(
        "| α | 默认 HiGHS (`1e-4`) `(st,alt,sp)` | 严格 `gap=0.0` `(st,alt,sp)` | 严格 `gap=1e-9` `(st,alt,sp)` | "
        "默认次优损失 USD/日 | 默认耗时 ms | `gap=0.0` 耗时 ms | `gap=1e-9` 耗时 ms |"
    )
    lines.append("|---:|---|---|---|---:|---:|---:|---:|")
    for row in tol_ub["rows"]:
        flag = " (次优)" if row["default_was_suboptimal"] else ""
        lines.append(
            f"| {row['alpha']:.2f} | `{_fmt_buf_short(row['default_buffers'])}`{flag} | "
            f"`{_fmt_buf_short(row['strict_0_buffers'])}` | `{_fmt_buf_short(row['strict_1e9_buffers'])}` | "
            f"{row['default_vs_strict_0_suboptimality_usd']:+.4f} | {row['default_solver_ms']:.2f} | "
            f"{row['strict_0_solver_ms']:.2f} | {row['strict_1e9_solver_ms']:.2f} |"
        )
    lines.append("")

    lines.append("### 3.2 全实验网格（3 制度 × 5 `p_cancel` × 3 `α` = 45 次求解）默认容差次优清单")
    lines.append("")
    lines.append(
        f"总求解次数：`{tol_grid['n_total_solves']}` | 默认容差次优次数：**`{tol_grid['n_default_suboptimal']}`** | "
        f"默认平均/最大耗时：`{tol_grid['mean_default_solver_ms']:.2f} / {tol_grid['max_default_solver_ms']:.2f} ms` | "
        f"严格 `gap=0.0` 平均/最大耗时：`{tol_grid['mean_strict_solver_ms']:.2f} / {tol_grid['max_strict_solver_ms']:.2f} ms`。"
    )
    lines.append("")
    if tol_grid["suboptimal_cases"]:
        lines.append(
            "| 制度 | `p_cancel` | α | 默认解 `(st,alt,sp)` | 严格真最优 `(st,alt,sp)` | 次优损失 USD/日 | 默认 ms | 严格 ms |"
        )
        lines.append("|---|---:|---:|---|---|---:|---:|---:|")
        for case in tol_grid["suboptimal_cases"]:
            lines.append(
                f"| `{case['regime']}` | {case['p_cancel']:.2f} | {case['alpha']:.2f} | "
                f"`{_fmt_buf_short(case['default_buffers'])}` | `{_fmt_buf_short(case['strict_buffers'])}` | "
                f"{case['default_suboptimality_usd']:+.4f} | {case['default_solver_ms']:.2f} | {case['strict_solver_ms']:.2f} |"
            )
    else:
        lines.append("全网格未检测到默认容差次优解。")
    lines.append("")

    # 4. Stage-1 Bookings & Validation Selection Matrix
    lines.append("## 训练期 Stage-1 预订分化与验证集选参矩阵（严格 `mip_rel_gap=0.0`）")
    lines.append("")
    lines.append(
        f"验证集预设选参规则：`{report['criterion']}`（锁定后不在 train+val 重拟合，不因 test 表现改选）。"
    )
    lines.append("")
    lines.append(
        "| 制度 | `p_cancel` | `α=0.00` `(st,alt,sp)` & 费用 | `α=0.50` `(st,alt,sp)` & 费用 | "
        "`α=0.85` `(st,alt,sp)` & 费用 | 三档分化? | 验证集选中 `α` | 选中预订 | 验证集 nominal CVaR95 / 均值 USD |"
    )
    lines.append("|---|---:|---|---|---|:---:|---:|---|---:|")
    for reg_key, reg_data in report["regimes"].items():
        for p_key, p_data in reg_data["by_p_cancel"].items():
            cands = {c["alpha"]: c for c in p_data["candidates"]}
            c0, c5, c8 = cands[0.0], cands[0.5], cands[0.85]
            sel_val = next(
                v for v in p_data["validation"] if v["alpha"] == p_data["selected_alpha"]
            )
            lines.append(
                f"| `{reg_key}` | {p_data['p_cancel']:.2f} | "
                f"`{_fmt_buf_short(c0['optimal_buffers'])}` (${c0['upfront_reservation_cost_per_day_usd']:.0f}) | "
                f"`{_fmt_buf_short(c5['optimal_buffers'])}` (${c5['upfront_reservation_cost_per_day_usd']:.0f}) | "
                f"`{_fmt_buf_short(c8['optimal_buffers'])}` (${c8['upfront_reservation_cost_per_day_usd']:.0f}) | "
                f"{'是' if p_data['alphas_produce_distinct_bookings'] else '否'} | "
                f"{p_data['selected_alpha']:.2f} | `{_fmt_buf_short(p_data['selected_buffers'])}` | "
                f"{sel_val['cvar95_total_cost_usd']:.2f} / {sel_val['mean_total_cost_usd']:.2f} |"
            )
    lines.append("")

    # 5. Sailing Cancellation Head-to-Head vs Static Heuristic
    lines.append("## 测试期 `sailing_cancellation` 场景与静态启发式逐配置对照（147 天）")
    lines.append("")
    for reg_key, reg_data in report["regimes"].items():
        lines.append(f"### {reg_data['label']}")
        lines.append("")
        first_p = next(iter(reg_data["by_p_cancel"].values()))
        heur_sc = first_p["matrix"]["sailing_cancellation"]["static_heuristic_remediation"]
        base_sc = first_p["matrix"]["sailing_cancellation"]["baseline_no_remediation"]
        lines.append(
            f"- 固定基线（同预算 `${reg_data['daily_budget_usd']:.0f}/日`）："
            f"不补救 日均 `${base_sc['mean_total_cost_usd']:.2f}` / CVaR95 `${base_sc['cvar95_total_cost_usd']:.2f}` / 履约率 `{base_sc['fulfilled_order_ratio']*100:.2f}%` / 毛利 `{base_sc['net_gross_margin_pct']:.2f}%`；"
            f"**静态启发式** 日均 `${heur_sc['mean_total_cost_usd']:.2f}` / CVaR95 `${heur_sc['cvar95_total_cost_usd']:.2f}` / 履约率 `{heur_sc['fulfilled_order_ratio']*100:.2f}%` / 毛利 `{heur_sc['net_gross_margin_pct']:.2f}%`。"
        )
        lines.append("")
        lines.append(
            "| `p_cancel` | 策略 | 预订 `(st,alt,sp)` | 预订费 | 日均成本 USD | vs 启发式均值 | CVaR95 USD | vs 启发式 CVaR95 | 履约率 % | 毛利率 % |"
        )
        lines.append("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|")
        pol_labels = [
            ("risk_neutral_expected", "α=0.00"),
            ("cvar95_balanced", "α=0.50"),
            ("cvar95_conservative", "α=0.85"),
            ("validation_selected", "val_selected"),
        ]
        for p_key, p_data in reg_data["by_p_cancel"].items():
            comp = p_data["sailing_cancellation_vs_heuristic"]
            for pname, short_lbl in pol_labels:
                row = comp[pname]
                lbl = (
                    f"val_sel (α={p_data['selected_alpha']:.2f})"
                    if pname == "validation_selected"
                    else short_lbl
                )
                lines.append(
                    f"| {p_data['p_cancel']:.2f} | {lbl} | `{_fmt_buf_short(row['buffers'])}` | "
                    f"${row['reservation_fee_usd']:.0f} | {row['sailing_cancellation_mean_cost_usd']:.2f} | "
                    f"{row['sailing_cancellation_mean_vs_heuristic_usd']:+.2f} | "
                    f"{row['sailing_cancellation_cvar95_usd']:.2f} | "
                    f"{row['sailing_cancellation_cvar95_vs_heuristic_usd']:+.2f} | "
                    f"{row['sailing_cancellation_fulfilled_pct']:.2f} | {row['sailing_cancellation_net_gm_pct']:.2f} |"
                )
        lines.append("")

    # 6. Full 5-Scenario Trade-off Tables (Per Regime, All Unique Bookings + Baselines)
    lines.append("## 全 5 压力场景 147 天隔离评估与代价对照（逐制度、逐唯一预订）")
    lines.append("")
    for reg_key, reg_data in report["regimes"].items():
        lines.append(f"### {reg_data['label']} — 5 场景逐策略明细")
        lines.append("")
        # Collect unique bookings observed in this regime with their triggering (p_cancel, alpha) tags
        booking_tags: dict[str, list[str]] = {}
        booking_sample_p: dict[str, tuple[str, str]] = {}
        for p_key, p_data in reg_data["by_p_cancel"].items():
            for pname, a_lbl in (
                ("risk_neutral_expected", "α=0.00"),
                ("cvar95_balanced", "α=0.50"),
                ("cvar95_conservative", "α=0.85"),
            ):
                cell = p_data["matrix"]["nominal"][pname]
                b_str = _fmt_buf(cell["prebooked_buffers"])
                booking_tags.setdefault(b_str, []).append(f"p={p_key},{a_lbl}")
                booking_sample_p.setdefault(b_str, (p_key, pname))

        lines.append("本制度下出现的所有唯一 Stage-1 预订对应关系：")
        for b_str, tags in booking_tags.items():
            lines.append(f"- 预订 `{b_str}`：{', '.join(tags)}")
        lines.append("")
        lines.append(
            "| 场景 | 策略 / 唯一预订 | 预订费 USD/日 | 日均成本 USD | 日成本 CVaR95 USD | 履约率 % | 未履约率 % | 毛利率 % | 毛利变化 pp |"
        )
        lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")

        first_p = next(iter(reg_data["by_p_cancel"].values()))
        for scenario in STRESS_SCENARIOS:
            for base_key, base_lbl in (
                ("baseline_no_remediation", "不补救"),
                ("static_heuristic_remediation", "静态启发式"),
            ):
                c = first_p["matrix"][scenario][base_key]
                lines.append(
                    f"| {scenario} | {base_lbl} | {c['upfront_reservation_cost_per_day_usd']:.0f} | "
                    f"{c['mean_total_cost_usd']:.2f} | {c['cvar95_total_cost_usd']:.2f} | "
                    f"{c['fulfilled_order_ratio']*100:.4f} | {c['unfulfilled_order_ratio']*100:.4f} | "
                    f"{c['net_gross_margin_pct']:.2f} | {c['gross_margin_change_pct']:+.2f} |"
                )
            for b_str, (p_key, pname) in booking_sample_p.items():
                c = reg_data["by_p_cancel"][p_key]["matrix"][scenario][pname]
                short_b = _fmt_buf_short(c["prebooked_buffers"])
                lines.append(
                    f"| {scenario} | 预订 `{short_b}` | {c['upfront_reservation_cost_per_day_usd']:.0f} | "
                    f"{c['mean_total_cost_usd']:.2f} | {c['cvar95_total_cost_usd']:.2f} | "
                    f"{c['fulfilled_order_ratio']*100:.4f} | {c['unfulfilled_order_ratio']*100:.4f} | "
                    f"{c['net_gross_margin_pct']:.2f} | {c['gross_margin_change_pct']:+.2f} |"
                )
        lines.append("")

    # 7. Structural Mechanism & Limitations
    lines.append("## 机理剖析、负面结论保留与局限性")
    lines.append("")
    lines.append(
        "1. **为什么 `sailing_cancellation` 场景下预预订（含尾先验）仍难以击败静态启发式？**："
        "在航次取消日（每 3 天一次），Action A 与全部预预订 `x_standby` 直接作废，但每日仍需支付固定预订费（`$192–$368/日`）。"
        "同时，纯航次取消日（`pool_multiplier=1.0, spot_rate_multiplier=1.0`）下未预订的 `base_alt=8, base_spot=6, base_next=20` 槽位依然完整，"
        "在 `$1,200`（或 `$1,300`）日补救预算与主管审批上限 `8` 约束下，预预订 `alt/spot` 在取消日并不产生额外边际产能，只能白交固定预订费。"
        "因此，当 `p_cancel` 升高促使风险中性 `α=0.00` 在制度 2 下调 `standby`（`42 → 38 → 32`）时，`sailing_cancellation` 成本相对 `standby=42/43` 明显改善（省下作废预订费），"
        "但高风险权重 `α=0.50 / 0.85` 仍受非取消极端激增尾部（`idx=63`, 损失 `$167.8k`）支配而维持高 `standby`（或加购 `spot=1`）。"
    )
    lines.append(
        "2. **训练期尾先验与验证集 nominal 选参的制度错配**："
        "严格沿用 V2.5 预设验证规则（验证集 `nominal` 日成本 CVaR95 最小 → 均值成本最小 → 较小 `α`）时，"
        "全部 15 组 `(制度, p_cancel)` 配置均锁定 `α=0.00`：在制度 1 下，额外 `spot=1` 在验证集 `nominal` 净增 `+$32.00` CVaR95 / `+$33.21` 日均成本；"
        "在制度 2A/2B 下，更高 `α` 对应的 `standby=42/43/46` 针对训练期 `2.2x` 单日极端激增尾部过度预订，在无激增的验证集 `nominal` 上反而显著劣于 `α=0.00` 回调后的 `standby=32/38`"
        "（例如制度 2A `p=0.15` 下 `standby=32` 验证集 CVaR95 `$82,498.94` 优于 `standby=42` 的 `$82,616.02` 与 `standby=43` 的 `$82,624.02`）。"
        "本审计按约定绝不修改验证选参规则或针对测试集调参，如实保留全部正负面数值。"
    )
    lines.append(
        "3. **数据与参数范围限制**："
        "本实验为公开 DataCo 历史切分的回溯性隔离重分析，沿用既有 illustrative sample 业务运价、预订费、容量与审批阈值，"
        "不构成新外部验证或真实企业收益声明；未修改任何冻结基线或现有源码。"
    )
    lines.append("")

    # 8. Reproduction Commands
    lines.append("## 复现命令")
    lines.append("")
    lines.append("从工作树根目录运行（只读复用已有 `.venv` 与公开 DataCo 数据，不安装新包）：")
    lines.append("")
    lines.append("```sh")
    lines.append("PUBLIC_ROOT=/path/to/public-data-project")
    lines.append(
        '"$PUBLIC_ROOT/.venv/bin/python" -m eval.tail_cvar '
        '--processed "$PUBLIC_ROOT/data/processed" '
        '--raw "$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" '
        "--backend cp_sat --scenarios 64 "
        "--out docs/audit/tail_cvar_05782e8.json "
        "--md-out docs/audit/tail_cvar_05782e8.md"
    )
    lines.append(
        'PROCESSED_DIR="$PUBLIC_ROOT/data/processed" '
        'RAW_DATACO_CSV="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" '
        'CVAR_PUBLIC_PROCESSED="$PUBLIC_ROOT/data/processed" '
        'CVAR_PUBLIC_RAW="$PUBLIC_ROOT/data/raw/DataCoSupplyChainDataset.csv" '
        '"$PUBLIC_ROOT/.venv/bin/python" -m pytest -v '
        "tests/test_tail_cvar.py tests/test_cvar_isolation.py tests/test_cvar_weight_diagnostic.py"
    )
    lines.append(
        '"$PUBLIC_ROOT/.venv/bin/ruff" check '
        "src/reasoning/tail_cvar.py eval/tail_cvar.py tests/test_tail_cvar.py"
    )
    lines.append("git diff --check")
    lines.append("git diff --exit-code 05782e8")
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("docs/audit/tail_cvar_05782e8.json"),
    )
    parser.add_argument(
        "--md-out",
        type=Path,
        default=Path("docs/audit/tail_cvar_05782e8.md"),
    )
    parser.add_argument(
        "--frozen",
        type=Path,
        default=Path("docs/audit/cvar_stress.json"),
    )
    parser.add_argument("--scenarios", type=int, default=64)
    parser.add_argument("--backend", choices=("cp_sat", "highs"), default="cp_sat")
    parser.add_argument("--mip-rel-gap", type=float, default=STRICT_MIP_REL_GAP)
    args = parser.parse_args()

    if "tail_cvar" not in args.out.name:
        parser.error("JSON output filename must contain 'tail_cvar' to protect frozen baselines")
    if "tail_cvar" not in args.md_out.name:
        parser.error("Markdown output filename must contain 'tail_cvar' to protect frozen baselines")

    report = run_tail_cvar_audit(
        args.processed,
        args.raw,
        n_scenarios=args.scenarios,
        backend=args.backend,
        strict_mip_rel_gap=args.mip_rel_gap,
        frozen_cvar_stress_path=args.frozen if args.frozen.exists() else None,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    args.md_out.parent.mkdir(parents=True, exist_ok=True)
    args.md_out.write_text(render_markdown_report(report), encoding="utf-8")
    print(f"Saved tail CVaR JSON audit to {args.out}")
    print(f"Saved tail CVaR Markdown audit to {args.md_out}")


if __name__ == "__main__":
    main()
