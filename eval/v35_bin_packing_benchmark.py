"""Run with python eval/v35_bin_packing_benchmark.py from the repository."""

import json
import random
import sys
from dataclasses import asdict, replace
from math import prod
from pathlib import Path
from statistics import mean

import ortools

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.optimization.bin_packing_3d import ALGORITHMS, RULES, Cargo, Container, solve

SEED = 35
BOX = Container((3000, 1800, 1800), 3600, 1800, 1800, cog_limit_pct=(35, 35, 40))
NOTICE = "公开合成规划基准（Bischoff–Ratcliff 风格分布，自行生成）。未经专业配载软件认证的装箱结果仅用于规划演示。"


def instance(n, kind="weak", strict=False, stops=1):
    rng = random.Random(SEED)
    dimensions = random.Random(SEED + 1)
    types = [(900, 800, 800), (1000, 700, 750), (850, 850, 700), (750, 650, 850)]
    items = []
    for i in range(n):
        size = rng.choice(types)
        if kind == "homogeneous":
            size = types[0]
        if kind == "strong":
            size = tuple(dimensions.randrange(4, 24) * 50 for _ in range(3))
        items.append(
            Cargo(
                str(i),
                size,
                rng.randint(95, 195),
                i % 3 == 0,
                strict and i % 2 == 0,
                100 if strict else 900,
                1 + i % stops,
            )
        )
    return replace(BOX, max_weight_kg=1850) if strict else BOX, items


def main():
    cases = {f"weak-{n}": instance(n) for n in (8, 10, 12, 25, 45, 70)}
    cases.update({kind: instance(25, kind) for kind in ("homogeneous", "strong")})
    cases["strict"] = instance(25, strict=True)
    for stops in (2, 3):
        cases[f"stops-{stops}"] = instance(25, stops=stops)
    rows = []
    for name, (box, items) in cases.items():
        group = []
        for alg in ALGORITHMS:
            if alg == "CP-SAT" and len(items) > 25:
                continue
            budget = 3 if alg == "CP-SAT" and len(items) < 25 else 1
            r = solve(box, items, alg, time_limit_s=budget, seed=SEED)
            ok = r.status != "TIME_LIMIT"
            group.append(
                {
                    "case": name,
                    "n": len(items),
                    "algorithm": alg,
                    "budget_s": budget,
                    "status": r.status,
                    "ms": r.elapsed_ms,
                    "budget_exhausted": r.budget_exhausted,
                    "ga_evaluations": r.ga_evaluations,
                    "packed": len(r.placements) if ok else None,
                    "volume_mm3": r.volume if ok else None,
                    "util_pct": 100 * r.volume / prod(box.size) if ok else None,
                    "loaded_pct": 100 * len(r.placements) / len(items) if ok else None,
                    "moves": r.audit.rehandling_moves if ok else None,
                    "violations": r.audit.violations if ok else None,
                    "bound_mm3": r.bound,
                    "solver_gap_pct": r.gap_pct,
                    "placements": [
                        {"id": p.cargo.id, "pos": p.pos, "size": p.size} for p in r.placements
                    ],
                    "order": r.audit.unload_order,
                }
            )
            print(name, alg, r.status, len(r.placements), round(r.elapsed_ms), flush=True)
        optimum = next((row["volume_mm3"] for row in group if row["status"] == "OPTIMAL"), None)
        for row in group:
            row["vs_opt_pct"] = (
                round(100 * (optimum - row["volume_mm3"]) / optimum, 2) if optimum else None
            )
        rows.extend(group)
    totals = {k: sum(r["violations"][k] for r in rows if r["violations"]) for k in RULES}
    assert not any(totals.values())
    out = ROOT / "docs/audit/v35_bin_packing_study"
    out.with_suffix(".json").write_text(
        json.dumps(
            {
                "notice": NOTICE,
                "seed": SEED,
                "ortools": ortools.__version__,
                "cases": {
                    k: {"container": asdict(c), "cargo": list(map(asdict, items))}
                    for k, (c, items) in cases.items()
                },
                "totals": totals,
                "rows": rows,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    lines = [
        "# V3.5 单箱最大装载体积研究",
        "",
        NOTICE,
        "",
        f"复现命令为 `python eval/v35_bin_packing_benchmark.py`。种子 {SEED}，OR-Tools {ortools.__version__} 单线程，整数毫米与千克。每场景单次运行，墙钟截止可能改变搜索进度。JSON 保存输入、坐标、朝向、卸货顺序、逐项违约、预算耗尽标记及 GA 实际解码的不同个体数（含截止时的部分解）。均值用未舍入数据计算。",
        "",
        "## 五算法对照",
        "",
        "仅对五法均有解的共同场景取算术平均。耗时包含建模与复核。装载率按件数，利用率按容积。",
        "",
        "|算法|共同场景数|毫秒|利用率 %|装载率 %|倒箱|违约|",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    common = {r["case"] for r in rows if r["algorithm"] == "CP-SAT" and r["volume_mm3"] is not None}
    for alg in ALGORITHMS:
        subset = [r for r in rows if r["case"] in common and r["algorithm"] == alg]
        if subset:
            lines.append(
                f"|{alg}|{len(subset)}|"
                + "|".join(
                    f"{mean(r[k] for r in subset):.2f}"
                    for k in ("ms", "util_pct", "loaded_pct", "moves")
                )
                + "|0|"
            )
    exact = [r for r in rows if r["algorithm"] == "CP-SAT"]
    by_case = {(r["case"], r["algorithm"]): r for r in rows}
    lines.extend(
        [
            "",
            "## 预算与约束的影响",
            "",
            (
                f"CP-SAT 共运行 {len(exact)} 次，其中 {sum(r['status'] == 'OPTIMAL' for r in exact)} 次证明最优，"
                f"{sum(r['status'] == 'FEASIBLE' for r in exact)} 次仅返回可行解，"
                f"{sum(r['status'] == 'TIME_LIMIT' for r in exact)} 次到时未返回方案。这些超时不计为零利用率，也不推断不可行。"
            ),
            "",
            "下表用相同的 25 件货物比较体积利用率变化。正数表示利用率上升。离散启发式可能因候选位置改变而得到更好方案。",
            "",
            "|算法|宽松单站 %|严格承重与易碎 Δ 百分点|两站 Δ 百分点|三站 Δ 百分点|",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for alg in ALGORITHMS[:-1]:
        base = by_case["weak-25", alg]["util_pct"]
        deltas = [by_case[k, alg]["util_pct"] - base for k in ("strict", "stops-2", "stops-3")]
        lines.append(f"|{alg}|{base:.2f}|" + "|".join(f"{d:+.2f}" for d in deltas) + "|")
    ties = sum(by_case[k, "EP"]["volume_mm3"] == by_case[k, "GA"]["volume_mm3"] for k in cases)
    lines.extend(
        [
            "",
            f"GA 在 {len(cases)} 个场景中有 {ties} 个与 EP 装入等体积，额外搜索未带来提升。尺寸实验固定各件重量，改变规格也会改变总供给体积。",
        ]
    )
    lines.extend(
        [
            "",
            "## 逐例结果",
            "",
            "weak-25 同时作为分布、宽松承重与单站基线。弱异构抽取四种规格，同质固定一种，强异构各边独立取 200–1150 mm。strict 将载重从 3600 降至 1850 kg、顶部承重从 900 降至 100 kg，偶数编号易碎。多站按编号轮转。",
            "",
            "CP-SAT 小样本预算 3 秒，25 件探测预算 1 秒，45/70 件未运行。其余每次 1 秒，GA 最多初代加五代，每代八个个体。界差为（上界减可行体积）除以上界，对优差仅使用 OPTIMAL 基准。— 表示无证明、无解返回或不适用。",
            "",
            "|场景|算法|状态|毫秒|利用率 %|装载率 %|倒箱|界差 %|对优差 %|违约|",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in rows:
        vals = [
            r[k]
            for k in (
                "case",
                "algorithm",
                "status",
                "ms",
                "util_pct",
                "loaded_pct",
                "moves",
                "solver_gap_pct",
                "vs_opt_pct",
            )
        ] + [sum(r["violations"].values()) if r["violations"] else None]
        lines.append(
            "|"
            + "|".join(
                "—" if x is None else str(round(x, 2) if isinstance(x, float) else x) for x in vals
            )
            + "|"
        )
    lines.extend(
        [
            "",
            "## 约束与局限",
            "",
            str(totals),
            "",
            "朝向为直立两种或轴向六种，门位于 −X，居中且底边齐地。按实际朝向直线提取，先移走前方遮挡件和直接承托的上层件。每件提前移至外部暂存区直至交付计一次，严格 LIFO 可行解必为零。门侧、门顶、箱壁及 −X 扫掠路径均要求净空，直接承托接触面和地板豁免。本组间隙为零，正间隙另由回归测试覆盖。支撑阈值 75%，载荷沿接触图自顶向下传递，每件承托货物对所有可达上层货物分别计入全重，同一来源经多条路径汇合只计一次。易碎品上方投影禁放。重心偏差按箱体全轴长归一，三轴限值 35%、35%、40%。",
            "",
            "FFD/BFD 使用面角点，EP 增加六向投影，GA 用 EP 解码且首个个体沿用 EP。启发式仅保留重心合格前缀。有限样本不代表行业表现，模型忽略车辆动态、绑扎及叉车转弯。",
        ]
    )
    out.with_suffix(".md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
