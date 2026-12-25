"""Single LLMProvider interface: OpenAI (20s timeout) + Deterministic Offline Fallback.

All runtime AWS Bedrock / multi-cloud SDK dead code is removed. Cloud deployment and
optional Bedrock extension architecture are documented in `docs/aws-deployment.md`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from openai import APIConnectionError, APITimeoutError, OpenAI

from src.config import settings
from src.rag.index import has_valid_openai_key

LANGUAGE_LABELS: dict[str, str] = {
    "en": "English",
    "zh": "Simplified Chinese (简体中文)",
    "zh-CN": "Simplified Chinese (简体中文)",
    "zh-TW": "Traditional Chinese (繁體中文)",
    "ja": "Japanese (日本語)",
    "es": "Spanish (Español)",
}


def is_chinese(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def detect_language(text: str, explicit_language: str | None = None) -> str:
    if explicit_language and explicit_language in LANGUAGE_LABELS:
        return explicit_language
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if is_chinese(text):
        return "zh-CN"
    return "en"


@dataclass(frozen=True)
class ProviderResult:
    text: str
    provider_used: str  # "openai" | "offline_deterministic"
    model_used: str
    degraded: bool
    error_type: str | None = None
    fallback_reason: str | None = None


class LLMProvider(Protocol):
    """Unified synthesis interface invoked at the end of the deterministic Copilot pipeline."""

    name: str

    def synthesize(
        self,
        user_message: str,
        pipeline_context: dict[str, Any],
        history: list[dict[str, str]] | None = None,
        language: str = "en",
    ) -> ProviderResult: ...


SYSTEM_PROMPT = """You are ChainCopilot, an enterprise supply-chain fulfillment risk & operations assistant.

Strict grounding rules:
1. Reply in the exact target language specified (`en` -> English, `zh-CN` -> Simplified Chinese, `zh-TW` -> Traditional Chinese, `ja` -> Japanese, `es` -> Spanish).
2. Ground every single number, probability, SHAP attribution, optimization result, and SOP citation strictly in `pipeline_context`. Never fabricate missing data or policy rules.
3. Explicitly label counterfactual risk shifts as **associational counterfactual estimates** (not strict causal effects; historical shipping mode choice is confounded).
4. If `rag_result.abstained` is true and no order diagnostic answers the user's question, honestly refuse to answer out-of-scope policy questions.
5. Cite policy rules inline using exact IDs from `rag_result.results` (e.g., `[SOP-01 §1.2]`, `[SOP-02 §2.2]`).
6. Transparently surface any `order_error`, `embedding_error`, or `optimization.status == "INFEASIBLE"` conflicts.
7. Never output LaTeX math syntax (`$...$`, `\\ge`, `\\le`). Use plain Unicode symbols (`≥`, `≤`, `→`, `%`) and leave spaces around `**bold**` spans adjacent to CJK punctuation.
"""


class OpenAIProvider:
    """OpenAI Chat Completions provider with explicit 20s timeout (`settings.llm_timeout_seconds`)."""

    name = "openai"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.openai_api_key
        self.base_url = base_url if base_url is not None else settings.openai_base_url
        self.model = model if model is not None else settings.openai_model
        self.timeout_seconds = float(
            timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        )

    def synthesize(
        self,
        user_message: str,
        pipeline_context: dict[str, Any],
        history: list[dict[str, str]] | None = None,
        language: str = "en",
    ) -> ProviderResult:
        client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout_seconds,
            max_retries=0,
        )
        messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        for item in (history or [])[-6:]:
            role = item.get("role")
            content = item.get("content")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

        target_label = LANGUAGE_LABELS.get(language, "English")
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Target response language: {target_label} ({language})\n"
                    f"User question: {user_message}\n\n"
                    f"Grounded pipeline_context (JSON):\n"
                    f"{json.dumps(pipeline_context, ensure_ascii=False)}"
                ),
            }
        )

        resp = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.2,
            max_tokens=1100,
        )
        return ProviderResult(
            text=(resp.choices[0].message.content or "").strip(),
            provider_used="openai",
            model_used=self.model,
            degraded=False,
        )


class DeterministicOfflineProvider:
    """Complete zero-network / no-key deterministic synthesizer grounded in tool outputs."""

    name = "offline"

    def synthesize(
        self,
        user_message: str,
        pipeline_context: dict[str, Any],
        history: list[dict[str, str]] | None = None,
        language: str = "en",
    ) -> ProviderResult:
        zh = language.startswith("zh")
        order = pipeline_context.get("order")
        order_error = pipeline_context.get("order_error")
        pred = pipeline_context.get("prediction")
        opt = pipeline_context.get("optimization")
        rag = pipeline_context.get("rag_result") or {}
        hits = rag.get("results") or []
        abstained = bool(rag.get("abstained"))
        emb_error = rag.get("embedding_error")
        citations_str = " ".join(dict.fromkeys(h["citation"] for h in hits[:3]))

        if order_error and not hits:
            text = (
                f"### 订单查询失败\n- {order_error}\n- 未编造任何预测或改派建议，请核对订单号。"
                if zh
                else f"### Order Lookup Failed\n- {order_error}\n- No risk score or rerouting plan was fabricated. Verify the order ID."
            )
            return ProviderResult(
                text=text,
                provider_used="offline_deterministic",
                model_used="deterministic-template-v2.1",
                degraded=True,
                error_type="order_not_found",
            )

        sections: list[str] = []

        if order_error:
            sections.append(
                f"### {'订单查询告警' if zh else 'Order Lookup Warning'}\n- {order_error}"
            )

        # 1. Calibrated ML + Actionable vs Contextual SHAP
        if order and pred:
            cal_pct = pred["calibrated_late_prob"] * 100
            raw_pct = pred["raw_late_prob"] * 100
            tier = pred["risk_level"]
            act = pred["actionable_shap"]
            act_lines = "\n".join(
                f"  - `{c['feature']}` = `{c['value']}` (SHAP `{c['shap_value']:+.4f}`)"
                for c in act.get("components", [])
            )
            ctx_lines = "\n".join(
                f"  - `{c['feature']}` = `{c['value']}` (SHAP `{c['shap_value']:+.4f}`)"
                for c in pred.get("contextual_shap", [])[:4]
            )
            if zh:
                sections.append(
                    f"### 1. 校准延误风险诊断 — `{order['order_id']}`\n"
                    f"- **路线与画像**：{order['Order Region']} ({order['Market']}) · {order['Category Name']} · "
                    f"`{order['Customer Segment']}` · **${float(order['Sales']):,.2f}** · `{order['Shipping Mode']}`\n"
                    f"- **校准延误概率**：**`{cal_pct:.1f}%`**（原始模型 `{raw_pct:.1f}%`，**{tier} Risk**）\n"
                    f"- **可干预特征组 SHAP（合并 `{act['combined_shap_value']:+.4f}`）**：\n{act_lines}\n"
                    f"- **不可干预上下文特征 SHAP（Top-4）**：\n{ctx_lines}\n"
                    f"- > 注：改派后风险变化属于**关联性反事实估计（Associational Counterfactual）**，非严格因果效应。"
                )
            else:
                sections.append(
                    f"### 1. Calibrated Delay Risk Diagnosis — `{order['order_id']}`\n"
                    f"- **Profile**: {order['Order Region']} ({order['Market']}) · {order['Category Name']} · "
                    f"`{order['Customer Segment']}` · **${float(order['Sales']):,.2f}** · `{order['Shipping Mode']}`\n"
                    f"- **Calibrated Delay Probability**: **`{cal_pct:.1f}%`** (raw `{raw_pct:.1f}%`, **{tier} Risk**)\n"
                    f"- **Actionable SHAP Group (combined `{act['combined_shap_value']:+.4f}`)**:\n{act_lines}\n"
                    f"- **Contextual SHAP (Non-intervenable Top-4)**:\n{ctx_lines}\n"
                    f"- > Note: Rerouting risk shifts are **associational counterfactual estimates**, not causal treatment effects."
                )

        # 2. Multi-Order Batch CP-SAT Optimizer
        if opt:
            if opt.get("status") == "INFEASIBLE":
                conflicts = "\n".join(f"  - {c}" for c in opt.get("conflict_diagnosis", []))
                sections.append(
                    f"### 2. {'CP-SAT 优化无解诊断' if zh else 'CP-SAT Optimization Infeasible'}\n"
                    f"- **Status**: `INFEASIBLE`\n{conflicts}"
                )
            else:
                cp = opt["cp_sat"]
                bfb = opt["bang_for_buck_greedy"]
                gain = opt["combinatorial_gain_vs_strong_greedy_usd"]
                budget = opt["constraints"]["total_budget_usd"]
                allocs = opt.get("allocations", [])
                focus = (
                    next((a for a in allocs if a["order_id"] == order["order_id"]), allocs[0])
                    if order and allocs
                    else (allocs[0] if allocs else None)
                )
                if zh:
                    focus_line = ""
                    if focus:
                        focus_line = (
                            f"- **焦点订单 `{focus['order_id']}`**："
                            f"`{focus['current_mode']}` → **`{focus['recommended_mode']}`**"
                            f"（升级费用 `${focus['upgrade_cost_usd']:.2f}`，"
                            f"延误率 `{focus['baseline_calibrated_prob']*100:.1f}%` → `{focus['new_calibrated_prob']*100:.1f}%`）\n"
                        )
                    sections.append(
                        f"### 2. 多订单共享运力 CP-SAT 优化（预算 ≤ ${budget:.2f}，N={opt['batch_size']}）\n"
                        f"{focus_line}"
                        f"- **CP-SAT 期望节省**：**`${cp['expected_savings_usd']:.2f}`**（升级 `{cp['upgraded_orders']}` 单，花费 `${cp['total_upgrade_cost_usd']:.2f}`）\n"
                        f"- **强基线 Bang-for-Buck Greedy**：`${bfb['expected_savings_usd']:.2f}`（CP-SAT 组合增益 **`+${gain:.2f}`**）"
                    )
                else:
                    focus_line = ""
                    if focus:
                        focus_line = (
                            f"- **Focus Order `{focus['order_id']}`**: "
                            f"`{focus['current_mode']}` → **`{focus['recommended_mode']}`** "
                            f"(cost `${focus['upgrade_cost_usd']:.2f}`, "
                            f"risk `{focus['baseline_calibrated_prob']*100:.1f}%` → `{focus['new_calibrated_prob']*100:.1f}%`)\n"
                        )
                    sections.append(
                        f"### 2. Batch CP-SAT Optimization (Budget ≤ ${budget:.2f}, N={opt['batch_size']})\n"
                        f"{focus_line}"
                        f"- **CP-SAT Expected Savings**: **`${cp['expected_savings_usd']:.2f}`** "
                        f"({cp['upgraded_orders']} upgraded, spend `${cp['total_upgrade_cost_usd']:.2f}`)\n"
                        f"- **Bang-for-Buck Greedy (Strong Baseline)**: `${bfb['expected_savings_usd']:.2f}` "
                        f"(CP-SAT gain **`+${gain:.2f}`**)"
                    )

        # 3. Hybrid RAG + Raw-Score Abstention Gate
        gate = rag.get("raw_gate_signals") or {}
        if abstained:
            emb_line = f"\n- **Embedding 降级原因**：`{emb_error}`" if (emb_error and zh) else (
                f"\n- **Embedding fallback**: `{emb_error}`" if emb_error else ""
            )
            if zh:
                sections.append(
                    f"### {'3. ' if order else ''}SOP 知识库拒答（Abstained）\n"
                    f"- 该问题未通过固定原始分拒答门（`max_vec={gate.get('max_vector_sim', 0):.3f}` < `{gate.get('vector_threshold')}` "
                    f"且 `max_bm25={gate.get('max_bm25', 0):.2f}` < `{gate.get('bm25_threshold')}`）。{emb_line}\n"
                    f"- 离线英文 ONNX Embedding 不具备跨语中文语义召回能力；若需无词表硬编码的中文检索，请启用 OpenAI 多语言 Embedding 或使用英文提问。"
                )
            else:
                sections.append(
                    f"### {'3. ' if order else ''}SOP Retrieval Abstained\n"
                    f"- Query did not clear the fixed raw-score gate (`max_vec={gate.get('max_vector_sim', 0):.3f}` < `{gate.get('vector_threshold')}` "
                    f"and `max_bm25={gate.get('max_bm25', 0):.2f}` < `{gate.get('bm25_threshold')}`).{emb_line}\n"
                    f"- To avoid fabricating policy rules, I decline to answer out-of-scope questions. Ask about escalation tiers, rerouting approvals, compensation SLAs, customs holds, warehouse reallocation, or Incoterms 2020."
                )
        elif hits:
            emb_note = (
                f"\n- *向量检索降级为 BM25（`{emb_error}`）*\n"
                if (emb_error and zh)
                else (f"\n- *Vector leg degraded to BM25 (`{emb_error}`)*\n" if emb_error else "")
            )
            bullets = "\n\n".join(
                f"**{i + 1}. {h['sop_title']} — {h['section']} {h['section_title']}** {h['citation']}\n{h['content']}"
                for i, h in enumerate(hits[:3])
            )
            hdr = (
                f"### {'3. ' if order else ''}SOP 检索依据（Raw-Score Gate Passed）"
                if zh
                else f"### {'3. ' if order else ''}Grounded SOP Policy Clauses"
            )
            sections.append(f"{hdr}{emb_note}\n\n{bullets}\n\n**Citations**: {citations_str}")

        return ProviderResult(
            text="\n\n".join(sections),
            provider_used="offline_deterministic",
            model_used="deterministic-template-v2.2",
            degraded=True,
        )


def synthesize_with_fallback(
    user_message: str,
    pipeline_context: dict[str, Any],
    history: list[dict[str, str]] | None = None,
    provider_override: str | None = None,
    openai_provider: LLMProvider | None = None,
    offline_provider: LLMProvider | None = None,
    language: str | None = None,
) -> ProviderResult:
    """Single-provider orchestrator: OpenAI (20s timeout) -> Deterministic Offline Fallback."""
    lang = detect_language(user_message, language)
    requested = (provider_override or settings.llm_provider or "openai").lower().strip()
    offline = offline_provider or DeterministicOfflineProvider()

    if requested == "offline":
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type=res.error_type or "offline_mode",
            fallback_reason="Offline deterministic mode explicitly selected.",
        )

    if requested != "openai":
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type="unknown_provider",
            fallback_reason=f"Unknown provider '{requested}'; fell back to deterministic offline synthesizer.",
        )

    if openai_provider is None and not has_valid_openai_key():
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type="no_api_key",
            fallback_reason="OPENAI_API_KEY not configured; executed deterministic offline synthesizer.",
        )

    primary = openai_provider or OpenAIProvider()
    try:
        return primary.synthesize(user_message, pipeline_context, history=history, language=lang)
    except (APITimeoutError, TimeoutError) as exc:
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type="llm_timeout",
            fallback_reason=(
                f"LLM call timed out after {settings.llm_timeout_seconds:.0f}s ({type(exc).__name__}); "
                "degraded cleanly to deterministic offline synthesizer."
            ),
        )
    except (APIConnectionError, Exception) as exc:  # noqa: BLE001
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type="llm_error",
            fallback_reason=(
                f"LLM call failed ({type(exc).__name__}: {exc}); "
                "degraded cleanly to deterministic offline synthesizer."
            ),
        )
