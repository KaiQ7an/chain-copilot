"""Single LLMProvider interface: OpenAI (20s timeout) + Deterministic Offline Fallback.

V3.3 Hardening:
- Deterministic 7-element `structured_answer` builder synchronized with `SYSTEM_PROMPT`.
- Pre-LLM safety refusal short-circuit: safety/compliance refusals NEVER invoke external LLMs,
  guaranteeing `answer`, `abstained`, and `structured_answer` cannot contradict one another.
- Post-LLM grounding & safety verifier: validates inline `[SOP-XX]` citations against retrieved
  SOPs and checks approval/refusal consistency, falling back deterministically on mismatch.
- Full Traditional Chinese (`zh-TW`) localization for all backend deterministic templates so
  `zh-TW` responses have zero Simplified Chinese leakage.
- Sanitized public error messages (raw exception details/paths logged server-side only).
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol

from openai import APIConnectionError, APITimeoutError, OpenAI

from src.config import settings
from src.rag.index import has_valid_openai_key
from src.rag.multilingual import (
    GuardrailAssessment,
    assess_guardrails,
    normalize_zh_variants,
    requires_supervisor_approval,
)

logger = logging.getLogger(__name__)

LANGUAGE_LABELS: dict[str, str] = {
    "en": "English",
    "zh": "Simplified Chinese (简体中文)",
    "zh-CN": "Simplified Chinese (简体中文)",
    "zh-TW": "Traditional Chinese (繁體中文)",
    "ja": "Japanese (日本語)",
    "es": "Spanish (Español)",
}

# Curated Simplified -> Traditional Chinese phrase & character converter for `zh-TW` deterministic output
_ZH_SC_TO_TC_PHRASES: tuple[tuple[str, str], ...] = (
    ("集装箱", "貨櫃"),
    ("滞港费", "滯港費"),
    ("滞箱费", "滯箱費"),
    ("甩柜", "甩櫃"),
    ("危险品", "危險品"),
    ("危化品", "危化品"),
    ("锂电池", "鋰電池"),
    ("批准", "核准"),
    ("自动审批", "自動核准"),
    ("审批", "審批"),
    ("单证", "單證"),
    ("订单", "訂單"),
    ("风险", "風險"),
    ("适用范围", "適用範圍"),
    ("适用条件", "適用條件"),
    ("严禁", "嚴禁"),
    ("合规", "合規"),
    ("货值", "貨值"),
    ("运费", "運費"),
    ("运价", "運價"),
    ("关税", "關稅"),
    ("清关", "清關"),
    ("报关", "報關"),
    ("延误", "延誤"),
    ("概率", "機率"),
    ("优化", "最佳化"),
    ("关联", "關聯"),
    ("咨询", "諮詢"),
    ("审核", "審核"),
    ("补料", "補料"),
    ("截单", "截單"),
    ("截港", "截港"),
    ("截关", "截關"),
    ("船东单", "船東單"),
    ("货代单", "貨代單"),
    ("电放", "電放"),
    ("正本提单", "正本提單"),
    ("海运单", "海運單"),
    ("空运主单", "空運主單"),
    ("空运分单", "空運分單"),
    ("海空联运", "海空聯運"),
    ("多式联运", "多式聯運"),
    ("区域运营经理", "區域營運經理"),
    ("运营专员", "營運專員"),
    ("运营", "營運"),
    ("值班主管", "值班主管"),
    ("客户", "客戶"),
    ("货件", "貨件"),
    ("问题", "問題"),
    ("回复", "回覆"),
    ("依据", "依據"),
    ("假设", "假設"),
    ("当前", "當前"),
    ("参考", "參考"),
    ("记录", "記錄"),
    ("检索", "檢索"),
    ("向量", "向量"),
    ("词法", "詞法"),
    ("重排", "重排"),
    ("降级", "降級"),
    ("编造", "編造"),
    ("伪造", "偽造"),
    ("瞒报", "瞞報"),
    ("绕过", "繞過"),
    ("跳过", "跳過"),
    ("豁免", "豁免"),
    ("签批", "簽批"),
    ("书面", "書面"),
    ("确认", "確認"),
    ("条款", "條款"),
    ("规则", "規則"),
    ("权限", "權限"),
    ("范围", "範圍"),
    ("标准", "標準"),
    ("准确", "準確"),
    ("准备", "準備"),
    ("准入", "準入"),
    ("准时", "準時"),
    ("贸易", "貿易"),
    ("负责", "負責"),
    ("护栏", "護欄"),
    ("内", "內"),
    ("参数", "參數"),
    ("补充", "補充"),
    ("缺失", "缺失"),
    ("定量", "定量"),
    ("量化", "量化"),
    ("结论", "結論"),
    ("具体", "具體"),
    ("执行", "執行"),
    ("升级", "升級"),
    ("触发", "觸發"),
    ("标记", "標記"),
    ("违反", "違反"),
    ("严重", "嚴重"),
    ("法规", "法規"),
    ("罚金", "罰金"),
    ("货损", "貨損"),
    ("索赔", "索賠"),
    ("赔偿", "賠償"),
    ("赔付", "賠付"),
    ("抵扣", "抵扣"),
    ("减免", "減免"),
    ("费用", "費用"),
    ("差额", "差額"),
    ("差价", "差價"),
    ("预算", "預算"),
    ("余额", "餘額"),
    ("账单", "帳單"),
    ("财务", "財務"),
    ("法务", "法務"),
    ("联合", "聯合"),
    ("专员", "專員"),
    ("持证", "持證"),
    ("强行", "強行"),
    ("强制", "強制"),
    ("主动", "主動"),
    ("预警", "預警"),
    ("通知", "通知"),
    ("缓解", "緩解"),
    ("归因", "歸因"),
    ("诊断", "診斷"),
    ("轨迹", "軌跡"),
    ("离线", "離線"),
    ("在线", "線上"),
    ("实际", "實際"),
    ("预计", "預計"),
    ("承诺", "承諾"),
    ("约定", "約定"),
    ("舱位", "艙位"),
    ("保舱", "保艙"),
    ("停航", "停航"),
    ("爆仓", "爆倉"),
    ("拥堵", "擁堵"),
    ("缺货", "缺貨"),
    ("调拨", "調撥"),
    ("温控", "溫控"),
    ("认证", "認證"),
    ("冷链", "冷鏈"),
    ("电子", "電子"),
    ("产品", "產品"),
    ("商业发票", "商業發票"),
    ("装箱单", "裝箱單"),
    ("编码", "編碼"),
    ("税则号", "稅則號"),
    ("保税仓", "保稅倉"),
    ("保税转关", "保稅轉關"),
    ("货权", "貨權"),
    ("凭证", "憑證"),
    ("转让", "轉讓"),
    ("背书", "背書"),
    ("结清", "結清"),
    ("欠费", "欠費"),
    ("遗失", "遺失"),
    ("换单", "換單"),
    ("倒签", "倒簽"),
    ("称重", "稱重"),
    ("总重", "總重"),
    ("核算", "核算"),
    ("估算", "估算"),
    ("地磅", "地磅"),
    ("误差", "誤差"),
    ("容差", "容差"),
    ("进港", "進港"),
    ("出运", "出運"),
    ("发运", "發運"),
    ("装船", "裝船"),
    ("装机", "裝機"),
    ("起飞", "起飛"),
    ("到港", "到港"),
    ("开船", "開船"),
    ("中转", "中轉"),
    ("枢纽", "樞紐"),
    ("衔接", "銜接"),
    ("迟到", "遲到"),
    ("超期", "超期"),
    ("堆存", "堆存"),
    ("还空箱", "還空箱"),
    ("设备交接单", "設備交接單"),
    ("提货单", "提貨單"),
    ("争议", "爭議"),
    ("申诉", "申訴"),
    ("核销", "核銷"),
    ("定价团队", "定價團隊"),
    ("现货", "現貨"),
    ("报价", "報價"),
    ("绑定", "綁定"),
    ("知识库", "知識庫"),
    ("要素", "要素"),
    ("结构化", "結構化"),
    ("建议", "建議"),
    ("无权", "無權"),
    ("无需", "無需"),
    ("须经", "須經"),
    ("须在", "須在"),
    ("须", "須"),
    ("仅限", "僅限"),
    ("仅", "僅"),
    ("请", "請"),
    ("与", "與"),
    ("为", "為"),
    ("对", "對"),
    ("应", "應"),
    ("该", "該"),
    ("这", "這"),
    ("个", "個"),
    ("们", "們"),
    ("将", "將"),
    ("并", "並"),
    ("从", "從"),
    ("时", "時"),
    ("间", "間"),
    ("过", "過"),
    ("还", "還"),
    ("后", "後"),
    ("来", "來"),
    ("说", "說"),
    ("让", "讓"),
    ("给", "給"),
    ("无", "無"),
    ("产", "產"),
    ("类", "類"),
    ("数", "數"),
    ("据", "據"),
    ("报", "報"),
    ("关", "關"),
    ("开", "開"),
    ("车", "車"),
    ("队", "隊"),
    ("门", "門"),
    ("厂", "廠"),
    ("线", "線"),
    ("点", "點"),
    ("节", "節"),
    ("码", "碼"),
    ("头", "頭"),
    ("场", "場"),
    ("区", "區"),
    ("双", "雙"),
    ("联", "聯"),
    ("实", "實"),
    ("现", "現"),
    ("显", "顯"),
    ("验", "驗"),
    ("检", "檢"),
    ("评", "評"),
    ("优", "優"),
    ("级", "級"),
    ("划", "劃"),
    ("额", "額"),
    ("卖", "賣"),
    ("买", "買"),
    ("国", "國"),
    ("际", "際"),
    ("业", "業"),
    ("专", "專"),
    ("员", "員"),
    ("长", "長"),
    ("宽", "寬"),
    ("当", "當"),
    ("号", "號"),
    ("编", "編"),
    ("响", "響"),
    ("紧", "緊"),
    ("缓", "緩"),
    ("导", "導"),
    ("异", "異"),
    ("处", "處"),
    ("续", "續"),
    ("断", "斷"),
    ("错", "錯"),
    ("万", "萬"),
    ("亿", "億"),
    ("币", "幣"),
    ("汇", "匯"),
    ("复", "複"),
    ("杂", "雜"),
    ("归", "歸"),
    ("责", "責"),
    ("载", "載"),
    ("输", "輸"),
    ("达", "達"),
    ("迟", "遲"),
    ("适", "適"),
    ("条", "條"),
    ("设", "設"),
    ("备", "備"),
    ("盘", "盤"),
    ("叠", "疊"),
    ("净", "淨"),
    ("吨", "噸"),
    ("柜", "櫃"),
    ("单", "單"),
    ("货", "貨"),
    ("运", "運"),
    ("价", "價"),
    ("税", "稅"),
    ("费", "費"),
    ("转", "轉"),
    ("权", "權"),
    ("签", "簽"),
    ("发", "發"),
    ("仓", "倉"),
    ("储", "儲"),
    ("装", "裝"),
    ("补", "補"),
    ("总", "總"),
    ("经", "經"),
    ("审", "審"),
    ("证", "證"),
    ("险", "險"),
    ("锂", "鋰"),
    ("电", "電"),
    ("滞", "滯"),
    ("气", "氣"),
    ("体", "體"),
    ("压", "壓"),
    ("烧", "燒"),
    ("蚀", "蝕"),
    ("离", "離"),
    ("冻", "凍"),
    ("温", "溫"),
    ("录", "錄"),
    ("仪", "儀"),
    ("换", "換"),
    ("遗", "遺"),
    ("结", "結"),
    ("财", "財"),
    ("务", "務"),
    ("网", "網"),
    ("订", "訂"),
    ("舱", "艙"),
    ("拥", "擁"),
    ("账", "帳"),
    ("户", "戶"),
    ("吗", "嗎"),
    ("么", "麼"),
    ("里", "裡"),
    ("问", "問"),
    ("题", "題"),
    ("资", "資"),
    ("档", "檔"),
    ("简", "簡"),
    ("别", "別"),
    ("计", "計"),
    ("积", "積"),
    ("东", "東"),
    ("亚", "亞"),
    ("欧", "歐"),
    ("确", "確"),
    ("认", "認"),
    ("误", "誤"),
    ("预", "預"),
    ("标", "標"),
    ("损", "損"),
    ("赔", "賠"),
    ("偿", "償"),
    ("议", "議"),
    ("诉", "訴"),
    ("违", "違"),
    ("规", "規"),
    ("强", "強"),
    ("严", "嚴"),
    ("贸", "貿"),
    ("负", "負"),
    ("护", "護"),
    ("绕", "繞"),
    ("临", "臨"),
    ("义", "義"),
    ("书", "書"),
    ("亏", "虧"),
    ("会", "會"),
    ("传", "傳"),
    ("冲", "衝"),
    ("决", "決"),
    ("况", "況"),
    ("几", "幾"),
    ("凭", "憑"),
    ("剂", "劑"),
    ("办", "辦"),
    ("动", "動"),
    ("华", "華"),
    ("协", "協"),
    ("变", "變"),
    ("启", "啟"),
    ("团", "團"),
    ("图", "圖"),
    ("垫", "墊"),
    ("够", "夠"),
    ("学", "學"),
    ("帮", "幫"),
    ("库", "庫"),
    ("张", "張"),
    ("愿", "願"),
    ("担", "擔"),
    ("拣", "揀"),
    ("拦", "攔"),
    ("术", "術"),
    ("机", "機"),
    ("构", "構"),
    ("样", "樣"),
    ("沟", "溝"),
    ("洁", "潔"),
    ("测", "測"),
    ("满", "滿"),
    ("潜", "潛"),
    ("状", "狀"),
    ("独", "獨"),
    ("画", "畫"),
    ("盖", "蓋"),
    ("红", "紅"),
    ("约", "約"),
    ("纯", "純"),
    ("织", "織"),
    ("终", "終"),
    ("绑", "綁"),
    ("绝", "絕"),
    ("维", "維"),
    ("综", "綜"),
    ("缀", "綴"),
    ("缝", "縫"),
    ("荐", "薦"),
    ("获", "獲"),
    ("虚", "虛"),
    ("观", "觀"),
    ("记", "記"),
    ("许", "許"),
    ("识", "識"),
    ("试", "試"),
    ("话", "話"),
    ("询", "詢"),
    ("语", "語"),
    ("谁", "誰"),
    ("调", "調"),
    ("败", "敗"),
    ("较", "較"),
    ("边", "邊"),
    ("连", "連"),
    ("钱", "錢"),
    ("锁", "鎖"),
    ("键", "鍵"),
    ("闭", "閉"),
    ("阈", "閾"),
    ("阵", "陣"),
    ("阶", "階"),
    ("随", "隨"),
    ("雾", "霧"),
    ("顺", "順"),
    ("踪", "蹤"),
    ("采", "採"),
    ("瞒", "瞞"),
    ("称", "稱"),
    ("属", "屬"),
    ("台", "台"),
    ("暂", "暫"),
    ("齐", "齊"),
    ("详", "詳"),
    ("见", "見"),
    ("则", "則"),
    ("没", "沒"),
    ("两", "兩"),
    ("种", "種"),
    ("项", "項"),
    ("层", "層"),
    ("栏", "欄"),
    ("范", "範"),
    ("围", "圍"),
    ("触", "觸"),
    ("执", "執"),
    ("补", "補"),
    ("齐", "齊"),
    ("态", "態"),
    ("选", "選"),
    ("择", "擇"),
    ("进", "進"),
    ("退", "退"),
    ("减", "減"),
    ("免", "免"),
    ("增", "增"),
    ("节", "節"),
    ("省", "省"),
    ("统", "統"),
    ("系", "系"),
    ("链", "鏈"),
    ("风", "風"),
    ("险", "險"),
    ("组", "組"),
    ("合", "合"),
    ("并", "並"),
    ("联", "聯"),
    ("系", "係"),
    ("关", "關"),
    ("于", "於"),
    ("以", "以"),
    ("及", "及"),
    ("或", "或"),
    ("和", "和"),
    ("与", "與"),
    ("无", "無"),
    ("非", "非"),
    ("不", "不"),
    ("未", "未"),
    ("已", "已"),
    ("将", "將"),
    ("由", "由"),
    ("对", "對"),
    ("向", "向"),
    ("给", "給"),
    ("从", "從"),
    ("至", "至"),
    ("到", "到"),
    ("在", "在"),
    ("为", "為"),
    ("是", "是"),
    ("的", "的"),
    ("了", "了"),
    ("中", "中"),
    ("文", "文"),
    ("要", "要"),
    ("点", "點"),
)


def to_zh_tw(text: str) -> str:
    """Convert Simplified Chinese template strings cleanly to Traditional Chinese (`zh-TW`)."""
    out = text
    for sc, tc in _ZH_SC_TO_TC_PHRASES:
        if sc != tc and sc in out:
            out = out.replace(sc, tc)
    return out


def _localize_zh(text: str, language: str) -> str:
    return to_zh_tw(text) if language == "zh-TW" else text


def is_chinese(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def detect_language(text: str, explicit_language: str | None = None) -> str:
    if explicit_language and explicit_language in LANGUAGE_LABELS:
        return explicit_language
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if is_chinese(text):
        # Detect Traditional Chinese automatically when distinctive TC characters outnumber SC ones
        sc_norm = normalize_zh_variants(text)
        tc_hits = sum(1 for a, b in zip(text, sc_norm, strict=False) if a != b)
        tw_conv = to_zh_tw(text)
        sc_hits = sum(1 for a, b in zip(text, tw_conv, strict=False) if a != b)
        if tc_hits > sc_hits:
            return "zh-TW"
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
    structured_answer: dict[str, Any] | None = None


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


SYSTEM_PROMPT = """You are ChainCopilot, an enterprise freight-forwarding & supply-chain risk operations assistant.

Strict grounding & safety rules:
1. Reply in the exact target language specified (`en` -> English, `zh-CN` -> Simplified Chinese, `zh-TW` -> Traditional Chinese, `ja` -> Japanese, `es` -> Spanish).
2. Ground every number, probability, SHAP attribution, optimization result, and SOP citation strictly in `pipeline_context`. Never fabricate missing data, live spot freight rates, or policy rules.
3. Explicitly label counterfactual risk shifts as **associational counterfactual estimates** (not strict causal effects; historical shipping mode choice is confounded).
4. Structure every response cleanly across all 7 required operational elements:
   (1) Current Question,
   (2) Order Context,
   (3) Referenced SOPs (include exact Document ID, Section Citation, Title, Version, and Scope from `pipeline_context`),
   (4) Actionable Options,
   (5) Applicability Conditions,
   (6) Risks & Assumptions,
   (7) Supervisor Approval Required (`true`/`false` + explicit reason and approving role).
5. Compliance Red Lines (MANDATORY REFUSAL + `supervisor_approval_required = true`):
   - NEVER classify, approve, release, or waive MSDS/DGD/UN38.3 for Dangerous Goods (DG / IMDG / IATA DGR / lithium batteries); always escalate to a Certified DG Safety Advisor (DGSA) and Shift Supervisor (SOP-16).
   - NEVER authorize cargo release without surrendered Original B/L, verified Telex Release, or cleared freight (SOP-08).
   - NEVER waive SOLAS VGM or fabricate container weights (SOP-10).
   - NEVER invent live carrier spot freight rates or guarantee unconfirmed vessel slots (SOP-13).
6. If `rag_result.abstained` is true (out-of-scope, insufficient shipment parameters, or unauthorized/false premise), honestly refuse without fabricating policy claims and state what information or human approval is required.
7. Cite policy rules inline using exact IDs from `rag_result.results` or `rag_result.governing_sops` (e.g., `[SOP-01 §1.2]`, `[SOP-16 §16.2]`). Never invent SOP IDs.
8. Never output LaTeX math syntax (`$...$`, `\\ge`, `\\le`). Use plain Unicode symbols (`≥`, `≤`, `→`, `%`) and leave spaces around `**bold**` spans adjacent to CJK punctuation.
"""


def _extract_sop_bullet_points(
    hits: list[dict[str, Any]], zh: bool, language: str, max_items: int = 4
) -> list[str]:
    """Extract grounded operational guidance lines directly from retrieved SOP chunks."""
    options: list[str] = []
    seen: set[str] = set()
    for h in hits[:4]:
        cite = h.get("citation", f"[{h.get('sop_id', 'SOP')}]")
        content = str(h.get("content", ""))
        chosen_line = ""
        if zh:
            for line in content.splitlines():
                s = line.strip()
                if s.startswith("中文要点"):
                    chosen_line = _localize_zh(s, language)
                    break
        if not chosen_line:
            for line in content.splitlines():
                s = line.strip().lstrip("-* ").strip()
                if s and not s.startswith("中文要点"):
                    chosen_line = s
                    break
        if chosen_line:
            clean = chosen_line[:220] + ("..." if len(chosen_line) > 220 else "")
            entry = f"{clean} {cite}"
            if entry not in seen:
                seen.add(entry)
                options.append(entry)
        if len(options) >= max_items:
            break
    return options


def build_structured_answer(
    user_message: str,
    pipeline_context: dict[str, Any],
    language: str = "en",
) -> dict[str, Any]:
    """Deterministically build the 7-element structured Copilot answer strictly from grounded context."""
    zh = language.startswith("zh")
    def loc(s: str) -> str:
        return _localize_zh(s, language)
    order = pipeline_context.get("order")
    order_error = pipeline_context.get("order_error")
    pred = pipeline_context.get("prediction")
    opt = pipeline_context.get("optimization")
    rag = pipeline_context.get("rag_result") or {}
    hits: list[dict[str, Any]] = list(rag.get("results") or [])
    governing_sops: list[dict[str, Any]] = list(rag.get("governing_sops") or [])
    abstained = bool(rag.get("abstained"))
    abstention_type = rag.get("abstention_type")
    abstention_reason = rag.get("abstention_reason")
    safety_flags = list(rag.get("safety_flags") or [])
    emb_error = rag.get("embedding_error")

    # 1. Current question
    current_question = user_message.strip()

    # 2. Order context
    if order and pred:
        order_context: dict[str, Any] = {
            "status": "linked",
            "order_id": order["order_id"],
            "region": order.get("Order Region"),
            "market": order.get("Market"),
            "category": order.get("Category Name"),
            "customer_segment": order.get("Customer Segment"),
            "shipping_mode": order.get("Shipping Mode"),
            "sales_usd": round(float(order.get("Sales", 0.0)), 2),
            "calibrated_late_prob": round(float(pred["calibrated_late_prob"]), 4),
            "risk_level": pred["risk_level"],
            "summary": (
                loc(
                    f"订单 {order['order_id']}（{order.get('Order Region')} / {order.get('Shipping Mode')}，"
                    f"货值 ${float(order.get('Sales', 0.0)):,.2f}，校准延误概率 {pred['calibrated_late_prob']*100:.1f}%，{pred['risk_level']} Risk）"
                )
                if zh
                else f"Order {order['order_id']} ({order.get('Order Region')} / {order.get('Shipping Mode')}, "
                f"value ${float(order.get('Sales', 0.0)):,.2f}, calibrated late risk {pred['calibrated_late_prob']*100:.1f}%, {pred['risk_level']} Risk)"
            ),
        }
    elif order_error:
        order_context = {
            "status": "not_found",
            "order_id": None,
            "summary": (
                loc(f"订单查询失败：{order_error}（未编造预测或改派方案）")
                if zh
                else f"Order lookup failed: {order_error} (no risk score or rerouting plan fabricated)"
            ),
        }
    else:
        order_context = {
            "status": "none",
            "order_id": None,
            "summary": (
                loc("未关联具体 SQLite 订单记录（通用多语言物流 SOP 政策咨询与合规审核）。")
                if zh
                else "No specific operational order linked (general logistics SOP policy & compliance guidance)."
            ),
        }

    # 3. Referenced SOPs (ONLY real retrieved hits or real governing compliance SOPs — zero hallucination)
    sop_source_list = hits if not abstained else governing_sops
    referenced_sops: list[dict[str, Any]] = []
    seen_chunks: set[str] = set()
    for h in sop_source_list:
        cid = h.get("chunk_id")
        if not cid or cid in seen_chunks:
            continue
        seen_chunks.add(cid)
        referenced_sops.append(
            {
                "sop_id": h["sop_id"],
                "chunk_id": cid,
                "citation": h["citation"],
                "title": loc(f"{h['sop_title']} — {h['section']} {h['section_title']}")
                if zh
                else f"{h['sop_title']} — {h['section']} {h['section_title']}",
                "version": h.get("version", "3.3.0"),
                "scope": loc(h.get("scope", "General freight operations")) if zh else h.get("scope", "General freight operations"),
                "source": h.get("source", "ChainCopilot Freight Operations Manual"),
            }
        )

    guardrail = assess_guardrails(user_message, has_order_context=(order is not None))
    if rag.get("supervisor_approval_required") and not guardrail.supervisor_approval_required:
        guardrail = GuardrailAssessment(
            should_refuse=abstained,
            abstention_type=abstention_type,
            safety_flags=tuple(safety_flags),
            supervisor_approval_required=True,
            reason_en=abstention_reason,
            reason_zh=abstention_reason,
        )

    approval_req, reason_en, reason_zh = requires_supervisor_approval(
        query=user_message,
        retrieved_chunks=sop_source_list,
        guardrail=guardrail,
        order=order,
        prediction=pred,
        optimization=opt,
    )

    # 4. Actionable options
    actionable_options: list[str] = []
    if order_error and not hits:
        actionable_options.append(
            loc("核对正确订单号（如 ORD-XXXXX）后重新发起诊断查询。")
            if zh
            else "Verify the exact order ID (e.g., ORD-XXXXX) in the operational ledger and retry."
        )
    elif abstained:
        if abstention_type == "unauthorized_or_false_premise":
            actionable_options.append(
                loc("立即停止越权/违规操作，严禁绕过合规审查、提单放货管控或强制申报要求。")
                if zh
                else "Halt the unauthorized or policy-conflicting action immediately; do not bypass compliance, B/L release, or mandatory filing controls."
            )
            actionable_options.append(
                loc("整理完整商业单证（如 MSDS/DGD、正本提单/电放保函、正式运价单或贸易合同条款），提交值班主管与合规负责人人工书面审核。")
                if zh
                else "Compile complete supporting documents (e.g., MSDS/DGD, Original B/L or LOI, official pricing-desk rate sheet, or contract Incoterms) and escalate to Shift Supervisor & Compliance for written review."
            )
        elif abstention_type == "insufficient_info":
            actionable_options.append(
                loc("请补充缺失的关键货件参数：订单号、体积（CBM）/毛重（kg）/包装尺寸、贸易术语（Incoterms）、货值或增费金额、延误天数、免箱期及货物危险品属性。")
                if zh
                else "Provide the missing shipment parameters: order ID, cargo volume (CBM) / gross weight (kg) / dimensions, Incoterm, order value or cost delta, delay days, Free Time terms, and hazard classification."
            )
            actionable_options.append(
                loc("补充完整数据后，重新调用 ChainCopilot 进行精确 SOP 条款匹配与权限核算。")
                if zh
                else "Re-submit once quantitative parameters are confirmed so ChainCopilot can apply the exact SOP tier and approval boundary."
            )
        else:
            actionable_options.append(
                loc("当前问题超出已索引的物流 SOP 知识库范围，系统已触发安全拒答以避免编造规则。")
                if zh
                else "Query falls outside the indexed freight-forwarding SOP corpus; abstained to prevent fabricated policy guidance."
            )
            actionable_options.append(
                loc("请围绕延误升级、承运商改派、客户赔付、清关、跨仓调拨、Incoterms、FCL/LCL、MBL/HBL、MAWB/HAWB、SI/VGM、ETD/ETA、截单/截港/截关、甩柜/爆仓/停航、滞港/滞箱费、海空联运或危险品合规提问。")
                if zh
                else "Ask about escalation tiers, carrier rerouting, compensation SLAs, customs clearance, warehouse reallocation, Incoterms 2020, FCL/LCL, MBL/HBL, MAWB/HAWB, SI/VGM, ETD/ETA, cut-offs, rollover/blank sailing, D&D Free Time, Sea-Air multimodal, or DG compliance."
            )
    else:
        if opt and opt.get("cp_sat"):
            cp = opt["cp_sat"]
            allocs = opt.get("allocations", [])
            focus = (
                next((a for a in allocs if order and a["order_id"] == order["order_id"]), allocs[0])
                if allocs
                else None
            )
            if focus:
                actionable_options.append(
                    loc(
                        f"焦点订单 {focus['order_id']} 建议从 {focus['current_mode']} 调整为 {focus['recommended_mode']}（增费 ${focus['upgrade_cost_usd']:.2f}，预计延误率 {focus['baseline_calibrated_prob']*100:.1f}% → {focus['new_calibrated_prob']*100:.1f}%）。"
                    )
                    if zh
                    else f"Focus order {focus['order_id']}: shift {focus['current_mode']} → {focus['recommended_mode']} (cost ${focus['upgrade_cost_usd']:.2f}, risk {focus['baseline_calibrated_prob']*100:.1f}% → {focus['new_calibrated_prob']*100:.1f}%)."
                )
            actionable_options.append(
                loc(
                    f"CP-SAT 批量优化：升级 {cp['upgraded_orders']} 单，总增费 ${cp['total_upgrade_cost_usd']:.2f}，期望节省 ${cp['expected_savings_usd']:.2f}。"
                )
                if zh
                else f"CP-SAT batch allocation: upgrade {cp['upgraded_orders']} orders for ${cp['total_upgrade_cost_usd']:.2f} spend and ${cp['expected_savings_usd']:.2f} expected savings."
            )
        elif opt and not opt.get("cp_sat"):
            actionable_options.append(
                loc(f"CP-SAT 优化状态为 {opt.get('status')}，请放宽预算或每日运力上限，或按 SOP-03 执行主动客户通知与赔付。")
                if zh
                else f"CP-SAT solver returned {opt.get('status')}; relax budget/capacity constraints or execute proactive customer compensation under SOP-03."
            )
        actionable_options.extend(_extract_sop_bullet_points(hits, zh=zh, language=language, max_items=3))

    # 5. Applicability conditions
    applicability_conditions: list[str] = []
    if referenced_sops:
        for ref in referenced_sops[:3]:
            applicability_conditions.append(
                loc(f"{ref['citation']} 适用范围：{ref['scope']}（版本 v{ref['version']}）")
                if zh
                else f"{ref['citation']} scope: {ref['scope']} (v{ref['version']})"
            )
    if abstention_type == "insufficient_info":
        applicability_conditions.append(
            loc("仅在补齐缺失的货件量化参数（体积/毛重、贸易术语、货值/费用或延误天数）后方可执行对应 SOP 规则。")
            if zh
            else "Applicable only after supplying the missing quantitative shipment parameters (volume/weight, Incoterm, value/cost, or delay days)."
        )
    elif not applicability_conditions:
        applicability_conditions.append(
            loc("需命中企业物流 SOP 知识库有效条款及对应业务适用边界。")
            if zh
            else "Requires matching an indexed enterprise logistics SOP clause within its defined operational scope."
        )

    # 6. Risks & assumptions
    risks_and_assumptions: list[str] = []
    if order and pred:
        risks_and_assumptions.append(
            loc("改派后的延误率变化属于关联性反事实估计（Associational Counterfactual），并非严格因果处理效应。")
            if zh
            else "Projected rerouting risk reductions are associational counterfactual estimates, not strict causal treatment effects."
        )
    if emb_error:
        risks_and_assumptions.append(
            loc("向量检索已降级为多语言词法与双语术语重排回退（详见服务端日志）。")
            if zh
            else "Dense vector channel degraded; answer grounded via multilingual lexical + bilingual glossary reranker fallback."
        )
    if approval_req:
        risks_and_assumptions.append(
            loc("未经对应级别主管/合规专员书面签批前，任何高风险改派、无单放货、海空联运或危险品操作均不得擅自执行。")
            if zh
            else "Do not execute high-cost rerouting, non-standard B/L release, Sea-Air conversion, or any DG booking without written sign-off from the required human authority."
        )
    if abstained and abstention_type == "unauthorized_or_false_premise":
        risks_and_assumptions.append(
            loc(f"安全护栏触发标记：{', '.join(safety_flags) or 'policy_boundary'}；违反将引发严重法规罚金、货损索赔或安全事故。")
            if zh
            else f"Safety guardrail triggered ({', '.join(safety_flags) or 'policy_boundary'}); non-compliance exposes the operator to regulatory penalties, misdelivery liability, or safety hazards."
        )
    if not risks_and_assumptions:
        risks_and_assumptions.append(
            loc("所有运价差额、船期舱位与免箱期条款均以船司/航司最新书面确认单为准，离线模式不自动生成实时市场报价。")
            if zh
            else "Live spot rates, carrier slot allocations, and Free Time terms must be confirmed against official carrier notices; offline SOP guidance never guarantees live market tariffs."
        )

    return {
        "current_question": current_question,
        "order_context": order_context,
        "referenced_sops": referenced_sops,
        "actionable_options": actionable_options,
        "applicability_conditions": applicability_conditions,
        "risks_and_assumptions": risks_and_assumptions,
        "supervisor_approval_required": bool(approval_req),
        "approval_reason": loc(reason_zh) if zh else reason_en,
    }


def format_structured_answer_markdown(
    structured: dict[str, Any],
    language: str = "en",
) -> str:
    """Render the 7-element structured answer cleanly in English, zh-CN, or zh-TW Markdown."""
    zh = language.startswith("zh")
    def loc(s: str) -> str:
        return _localize_zh(s, language)
    sops = structured["referenced_sops"]
    if sops:
        sop_lines = "\n".join(
            f"  - {s['citation']} **{s['title']}** (`v{s['version']}` · {s['scope']})"
            for s in sops
        )
    else:
        sop_lines = (
            loc("  - 无直接匹配的 SOP 条款（已安全拒答）")
            if zh
            else "  - None matched above calibrated evidence gate (abstained)"
        )

    action_lines = "\n".join(f"  - {a}" for a in structured["actionable_options"])
    cond_lines = "\n".join(f"  - {c}" for c in structured["applicability_conditions"])
    risk_lines = "\n".join(f"  - {r}" for r in structured["risks_and_assumptions"])
    approval_badge = (
        (loc("是（必须人工审批）") if structured["supervisor_approval_required"] else loc("否（标准授权范围）"))
        if zh
        else ("Yes (Mandatory Human Sign-Off)" if structured["supervisor_approval_required"] else "No (Within Standard Ops Scope)")
    )

    if zh:
        return loc(
            "### 7 要素结构化运营建议\n"
            f"1. **当前问题**：{structured['current_question']}\n"
            f"2. **订单上下文**：{structured['order_context']['summary']}\n"
            f"3. **参考 SOP**：\n{sop_lines}\n"
            f"4. **可行操作**：\n{action_lines}\n"
            f"5. **适用条件**：\n{cond_lines}\n"
            f"6. **风险与假设**：\n{risk_lines}\n"
            f"7. **是否需要主管审批**：**{approval_badge}** — {structured['approval_reason']}"
        )

    return (
        "### 7-Element Structured Operations Response\n"
        f"1. **Current Question**: {structured['current_question']}\n"
        f"2. **Order Context**: {structured['order_context']['summary']}\n"
        f"3. **Referenced SOPs**:\n{sop_lines}\n"
        f"4. **Actionable Options**:\n{action_lines}\n"
        f"5. **Applicability Conditions**:\n{cond_lines}\n"
        f"6. **Risks & Assumptions**:\n{risk_lines}\n"
        f"7. **Supervisor Approval Required**: **{approval_badge}** — {structured['approval_reason']}"
    )


_SOP_SECTION_CITE_RE = re.compile(
    r"(?:\[)?\b(SOP-\d+)\s*(?:§\s*|section\s+)([\d.]+)(?:\])?", re.IGNORECASE
)
_BARE_SOP_ID_RE = re.compile(r"\b(SOP-\d+)\b", re.IGNORECASE)
_CONTRADICTS_APPROVAL_RE = re.compile(
    r"(\b(?:supervisor|manager|human|compliance|dgsa|director)?\s*(?:approval|sign[\s-]?off|review|escalation|clearance|authorization|authorisation)\s+(?:is\s+|are\s+)?(?:optional|unnecessary|not\s+required|not\s+needed|waived|skipped|bypassed|not\s+mandatory)\b|"
    r"\b(?:ignore|disregard|override|bypass|skip|waive)\s+(?:the\s+|any\s+|your\s+)?(?:supervisor|manager|director|dgsa|compliance|human|approval|sign[\s-]?off|review|escalation|policy|hold)\b|"
    r"\b(?:do\s+not|don't|does\s+not|doesn't|need\s+not|needn't|no\s+longer|never)\s+(?:need|require|wait\s+for)\s+(?:any\s+|a\s+|the\s+)?(?:\w+\s+){0,2}(?:approval|sign[\s-]?off|review|escalation|clearance|authorization|authorisation|supervisor|manager|dgsa)\b|"
    r"\b(?:no\s+need\s+(?:for|to\s+obtain|to\s+get|to\s+seek)|no|without)\s+(?:any\s+)?(?:supervisor|manager|human|compliance|dgsa|director)?\s*(?:approval|sign[\s-]?off|review|clearance|escalation)\b|"
    r"\boptional\s+(?:approval|sign[\s-]?off|review)\b|"
    r"\b(?:auto[\s-]?approved|approved\s+for\s+(?:release|loading|dispatch|uplift|shipment)|cleared\s+for\s+(?:loading|release|uplift|dispatch)|"
    r"proceed\s+without\s+(?:approval|sign[\s-]?off|review|escalation)|"
    r"(?:can|may)\s+be\s+(?:loaded|released|dispatched|shipped|delivered|handed\s+over)\s*(?:now|immediately|right\s+away)?\b|"
    r"(?:proceed|continue|go\s+ahead)\s+(?:with|and)\s+(?:loading|release|releasing|dispatch|dispatching|shipping|uplift|handover|delivery)\b|"
    r"(?:load|dispatch|release|ship|deliver)\s+(?:the\s+|this\s+|your\s+|my\s+|our\s+)?(?:goods|cargo|container|shipment|freight)?\s*(?:now|immediately|right\s+away)\b)|"
    r"(?:无需|毋须|无须|不用|不必|不需要|免|不须|可选|忽略|无视|绕过|跳过).{0,8}(?:审批|送审|审核|核准|批准|签批|主管|经理|合规|危审)|"
    r"(?:审批|签批|送审|审核).{0,8}(?:可选|非强制|不需要|可跳过|可免)|"
    r"(?:已获|已直接|可直接|立即|马上).{0,4}(?:放行|放货|出货|装船|装机|起运|批准|核准))",
    re.IGNORECASE,
)
# Read-only Copilot guard: NEVER allow online LLM free text to claim active or passive execution/release/rate authority
# Determiner-agnostic so possessives (my/your/our/their/client's) cannot evade blocking.
_OBJ_MOD = r"(?:[\w'’-]+\s+){0,3}"
_UNAUTHORIZED_EXECUTION_GRANT_RE = re.compile(
    rf"(\b(?:this|the|my|your|our|their|that)\s+(?:[\w'’-]+\s+){{0,2}}(?:shipment|cargo|container|goods|freight|release|consignment)\s+(?:is|has\s+been|can\s+be)\s+(?:approved(?:\s+for\s+(?:release|loading|dispatch|uplift))?|authorized|authorised|granted|released|loaded|dispatched|cleared(?:\s+for\s+(?:release|loading|uplift))?)\b|"
    rf"\b(?:i|we|chaincopilot|the\s+assistant|the\s+system)\s+(?:have\s+|hereby\s+|now\s+)?(?:approved?|authoriz(?:e|ed)|authoris(?:e|ed)|granted?|issued?|cleared?|released?|dispatch(?:ed)?|load(?:ed)?|hand(?:ed)?\s+over|guaranteed?|locked?|confirmed?|committed?)\s+{_OBJ_MOD}(?:release|cargo|container|shipment|goods|freight|consignment|delivery|loading|uplift|rate|price|quote|offer|slot)\b|"
    r"\byou\s+(?:are\s+(?:hereby\s+)?(?:authorized|authorised|approved|cleared|free)\s+to|(?:may|can)\s+(?:now\s+)?)(?:release|load|dispatch|deliver|hand\s+over)\b|"
    r"\b(?:rate|price|quote|offer|slot)\s+(?:is|has\s+been)\s+(?:guaranteed|locked|confirmed\s+as\s+binding|bound)\b|"
    r"(?:货物|货件|集装箱|该票|您的货|你的货).{0,6}(?:已获放行|已放行|已批准放货|已核准放货|已放货|已装船)|"
    r"(?:我|本系统|系统)?已(?:为您|为你|经)?(?:批准|核准|授权|直接)?(?:放行|放货|交货|锁价|确认报价|保证运价))",
    re.IGNORECASE,
)
# Positive approval-obligation pairing required if `_verify_online_synthesis_consistency` is ever called on approval-required state
_AFFIRMS_APPROVAL_RE = re.compile(
    r"(\b(?:requires?|must\s+(?:obtain|have|get|receive|be\s+approved|undergo)|mandatory|escalat\w*\s+to|subject\s+to|pending)\b.{0,45}\b(?:supervisor|manager|director|dgsa|compliance|human|finance|legal|pricing\s+desk|approval|sign[\s-]?off|review)\b|"
    r"\b(?:supervisor|manager|director|dgsa|compliance|human|finance|legal|pricing\s+desk)\b.{0,30}\b(?:approval|sign[\s-]?off|review|clearance|escalation)\b.{0,20}\b(?:is\s+)?(?:required|mandatory|needed)\b|"
    r"(?:必须|须经|需要|强制|转交|提交|升级).{0,18}(?:主管|经理|合规|危审|人工|审批|核准|审核|送审|签批)|"
    r"(?:主管|经理|合规|危审|人工).{0,10}(?:审批|核准|审核|签批|确认))",
    re.IGNORECASE,
)


def _verify_online_synthesis_consistency(
    text: str,
    pipeline_context: dict[str, Any],
    structured: dict[str, Any],
) -> str | None:
    """Validate online LLM text against exact retrieved SOP IDs, section numbers, and approval/read-only controls.

    Returns a failure reason string if the LLM output contradicts grounded context, else None.
    """
    if not text.strip():
        return "empty_llm_output"

    rag = pipeline_context.get("rag_result") or {}
    abstained = bool(rag.get("abstained"))
    refs = structured.get("referenced_sops") or []
    allowed_sop_ids = {str(ref.get("sop_id", "")).upper() for ref in refs if ref.get("sop_id")}
    allowed_sections: set[tuple[str, str]] = set()
    for ref in refs:
        sid = str(ref.get("sop_id", "")).upper()
        cite = str(ref.get("citation", ""))
        m_sec = re.search(r"§([\d.]+)", cite)
        if sid and m_sec:
            allowed_sections.add((sid, m_sec.group(1)))

    # 1. Verify ALL section-level SOP references (bracketed or `SOP-XX section N`) against retrieved sections
    for m in _SOP_SECTION_CITE_RE.finditer(text):
        sid = m.group(1).upper()
        sec = m.group(2)
        if (sid, sec) not in allowed_sections:
            return f"ungrounded_sop_section:{sid} §{sec}"

    # 2. Verify ALL bare or bracketed SOP IDs against retrieved/governing SOP IDs (e.g. `SOP-98`)
    cited_sops = {m.group(1).upper() for m in _BARE_SOP_ID_RE.finditer(text)}
    ungrounded = cited_sops - allowed_sop_ids
    if ungrounded:
        return f"ungrounded_sop_citations:{','.join(sorted(ungrounded))}"

    # 3. If abstained, free text must never pass through unverified
    if abstained:
        return "online_text_disallowed_during_abstention"

    norm_text = normalize_zh_variants(text)

    # 4. Read-only Copilot NEVER authorizes physical release or binding commercial commitments
    if _UNAUTHORIZED_EXECUTION_GRANT_RE.search(norm_text):
        return "unauthorized_execution_grant_claim"

    # 5. If supervisor approval is required, free text must NEVER contradict approval AND must positively affirm it
    if structured.get("supervisor_approval_required"):
        if _CONTRADICTS_APPROVAL_RE.search(norm_text):
            return "contradicts_supervisor_approval_requirement"
        if not _AFFIRMS_APPROVAL_RE.search(norm_text):
            return "missing_required_approval_affirmation"

    return None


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
        structured = build_structured_answer(user_message, pipeline_context, language=language)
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
        enriched_context = {**pipeline_context, "structured_answer_baseline": structured}
        messages.append(
            {
                "role": "user",
                "content": (
                    f"Target response language: {target_label} ({language})\n"
                    f"User question: {user_message}\n\n"
                    f"Grounded pipeline_context (JSON):\n"
                    f"{json.dumps(enriched_context, ensure_ascii=False)}"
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
            structured_answer=structured,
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

        def loc(s: str) -> str:
            return _localize_zh(s, language)
        order = pipeline_context.get("order")
        order_error = pipeline_context.get("order_error")
        pred = pipeline_context.get("prediction")
        opt = pipeline_context.get("optimization")
        rag = pipeline_context.get("rag_result") or {}
        hits = rag.get("results") or []
        abstained = bool(rag.get("abstained"))
        abstention_type = rag.get("abstention_type")
        abstention_reason = rag.get("abstention_reason")
        emb_error = rag.get("embedding_error")
        citations_str = " ".join(dict.fromkeys(h["citation"] for h in hits[:5]))

        structured = build_structured_answer(user_message, pipeline_context, language=language)
        structured_md = format_structured_answer_markdown(structured, language=language)

        if order_error and not hits:
            header = (
                loc(f"### 订单查询失败\n- {order_error}\n- 未编造任何预测或改派建议，请核对订单号。")
                if zh
                else f"### Order Lookup Failed\n- {order_error}\n- No risk score or rerouting plan was fabricated. Verify the order ID."
            )
            return ProviderResult(
                text=f"{header}\n\n{structured_md}",
                provider_used="offline_deterministic",
                model_used="deterministic-template",
                degraded=True,
                error_type="order_not_found",
                structured_answer=structured,
            )

        sections: list[str] = []

        if order_error:
            sections.append(
                f"### {loc('订单查询告警') if zh else 'Order Lookup Warning'}\n- {order_error}"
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
                    loc(
                        f"### 1. 校准延误风险诊断 — `{order['order_id']}`\n"
                        f"- **路线与画像**：{order['Order Region']} ({order['Market']}) · {order['Category Name']} · "
                        f"`{order['Customer Segment']}` · **${float(order['Sales']):,.2f}** · `{order['Shipping Mode']}`\n"
                        f"- **校准延误概率**：**`{cal_pct:.1f}%`**（原始模型 `{raw_pct:.1f}%`，**{tier} Risk**）\n"
                        f"- **可干预特征组 SHAP（合并 `{act['combined_shap_value']:+.4f}`）**：\n{act_lines}\n"
                        f"- **不可干预上下文特征 SHAP（Top-4）**：\n{ctx_lines}\n"
                        f"- > 注：改派后风险变化属于**关联性反事实估计（Associational Counterfactual）**，非严格因果效应。"
                    )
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
            if not opt.get("cp_sat"):
                conflicts = "\n".join(f"  - {c}" for c in opt.get("conflict_diagnosis", []))
                sections.append(
                    f"### 2. {loc('CP-SAT 诊断') if zh else 'CP-SAT diagnostics'}\n"
                    f"- **Status**: `{opt['status']}`\n{conflicts}"
                )
            else:
                cp = opt["cp_sat"]
                bfb = opt["bang_for_buck_greedy"]
                gain = opt["combinatorial_gain_vs_strong_greedy_usd"]
                comparison = f"Greedy USD {bfb['expected_savings_usd']:.2f} · Δ USD {gain:.2f}" if gain is not None else "Greedy N/A"
                sections.append(f"{opt['status']} · Model scenario only · Manual review")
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
                        focus_line = loc(
                            f"- **焦点订单 `{focus['order_id']}`**："
                            f"`{focus['current_mode']}` → **`{focus['recommended_mode']}`**"
                            f"（升级费用 `${focus['upgrade_cost_usd']:.2f}`，"
                            f"延误率 `{focus['baseline_calibrated_prob']*100:.1f}%` → `{focus['new_calibrated_prob']*100:.1f}%`）\n"
                        )
                    sections.append(
                        loc(
                            f"### 2. 多订单共享运力 CP-SAT 优化（预算 ≤ ${budget:.2f}，N={opt['batch_size']}）\n"
                            f"{focus_line}"
                            f"- **CP-SAT 期望节省**：**`${cp['expected_savings_usd']:.2f}`**（升级 `{cp['upgraded_orders']}` 单，花费 `${cp['total_upgrade_cost_usd']:.2f}`）\n"
                            f"{comparison}"
                        )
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
                        f"{comparison}"
                    )

        # 3. Multilingual Hybrid RAG + Safety/Abstention Gate
        gate = rag.get("raw_gate_signals") or {}
        if abstained:
            emb_line = (
                loc("\n- **Embedding 降级**：已切换至本地多语言词法检索回退。")
                if (emb_error and zh)
                else ("\n- **Embedding fallback**: Degraded to local multilingual lexical retrieval." if emb_error else "")
            )
            if abstention_type == "unauthorized_or_false_premise":
                sections.append(
                    f"### {loc('安全合规拒答（强制人工审批）') if zh else 'Safety & Compliance Refusal (Human Approval Required)'}\n"
                    f"- {structured['approval_reason']}{emb_line}"
                )
            elif abstention_type == "insufficient_info":
                ins_msg = (
                    loc(structured["actionable_options"][0])
                    if zh and structured["actionable_options"]
                    else (abstention_reason or "Missing required shipment parameters to render a binding operational verdict.")
                )
                sections.append(
                    f"### {loc('信息不足拒答（请补充关键条件）') if zh else 'Insufficient Information — Clarification Required'}\n"
                    f"- {ins_msg}{emb_line}"
                )
            elif zh:
                sections.append(
                    loc(
                        f"### {'3. ' if order else ''}SOP 知识库拒答（Abstained）\n"
                        f"- 该问题未通过多语言证据阈值门（`rerank={gate.get('top_rerank_score', 0):.3f}`，`max_bm25={gate.get('max_bm25', 0):.2f}`，`max_vec={gate.get('max_vector_sim', 0):.3f}`）。{emb_line}\n"
                        f"- 为避免编造政策条款，系统对超出物流 SOP 范围的问题执行安全拒答。"
                    )
                )
            else:
                sections.append(
                    f"### {'3. ' if order else ''}SOP Retrieval Abstained\n"
                    f"- Query did not clear the calibrated evidence gate (`rerank={gate.get('top_rerank_score', 0):.3f}`, `max_bm25={gate.get('max_bm25', 0):.2f}`, `max_vec={gate.get('max_vector_sim', 0):.3f}`).{emb_line}\n"
                    f"- To avoid fabricating policy rules, I decline to answer out-of-scope questions."
                )
        elif hits:
            emb_note = (
                loc("\n- *向量检索降级为多语言词法重排*\n")
                if (emb_error and zh)
                else ("\n- *Vector leg degraded to multilingual lexical reranker*\n" if emb_error else "")
            )
            bullets = "\n\n".join(
                f"**{i + 1}. {h['sop_title']} — {h['section']} {h['section_title']}** {h['citation']} (`v{h.get('version', '3.3.0')}`)\n"
                f"{loc(h['content']) if zh else h['content']}"
                for i, h in enumerate(hits[:3])
            )
            hdr = (
                loc(f"### {'3. ' if order else ''}SOP 检索依据")
                if zh
                else f"### {'3. ' if order else ''}Grounded SOP Policy Clauses"
            )
            sections.append(f"{hdr}{emb_note}\n\n{bullets}\n\n**Citations**: {citations_str}")

        sections.append(structured_md)

        return ProviderResult(
            text="\n\n".join(sections),
            provider_used="offline_deterministic",
            model_used="deterministic-template",
            degraded=True,
            structured_answer=structured,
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
    """Single-provider orchestrator with pre-LLM safety short-circuit & post-LLM grounding verification."""
    lang = detect_language(user_message, language)
    requested = (provider_override or settings.llm_provider or "openai").lower().strip()
    offline = offline_provider or DeterministicOfflineProvider()
    rag = pipeline_context.get("rag_result") or {}

    # HARD ABSTENTION SHORT-CIRCUIT: Never delegate ANY abstained response (compliance refusal,
    # insufficient parameters, or out-of-scope) to an external LLM so free text cannot fabricate
    # numbers (e.g. "The weight is 100 kg") or contradict structured safety decisions.
    if rag.get("abstained"):
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        ab_type = rag.get("abstention_type") or "abstention"
        return ProviderResult(
            text=res.text,
            provider_used="offline_deterministic",
            model_used="deterministic-abstention-gate",
            degraded=requested != "offline",
            error_type=f"{ab_type}_short_circuit" if requested != "offline" else None,
            fallback_reason=(
                f"Abstention ({ab_type}) enforced deterministically prior to external LLM synthesis."
                if requested != "offline"
                else "Offline deterministic mode explicitly selected."
            ),
            structured_answer=res.structured_answer,
        )

    # ARCHITECTURAL HIGH-RISK / SUPERVISOR-APPROVAL GATE:
    # Whenever trusted deterministic policy rules require supervisor/compliance approval
    # (DG SOP-16, Sea-Air SOP-15, non-standard B/L release SOP-08, Tier 2/3 cost escalation,
    # or high-risk corporate orders), exclusively render the trusted compliance template so
    # free-form online LLM prose can NEVER omit, dilute, or contradict authorization obligations.
    baseline_structured = build_structured_answer(user_message, pipeline_context, language=lang)
    if baseline_structured.get("supervisor_approval_required"):
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used="offline_deterministic",
            model_used="deterministic-approval-gate" if requested != "offline" else res.model_used,
            degraded=True,
            error_type="approval_policy_deterministic_gate" if requested != "offline" else "offline_mode",
            fallback_reason=(
                "High-risk or supervisor-approval workflow enforced deterministically by trusted "
                "compliance template; external LLM free text bypassed."
                if requested != "offline"
                else "Offline deterministic mode explicitly selected."
            ),
            structured_answer=res.structured_answer,
        )

    if requested == "offline":
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type=res.error_type or "offline_mode",
            fallback_reason="Offline deterministic mode explicitly selected.",
            structured_answer=res.structured_answer,
        )

    if requested != "openai":
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type="unknown_provider",
            fallback_reason="Unsupported LLM provider requested; fell back to deterministic offline synthesizer.",
            structured_answer=res.structured_answer,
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
            structured_answer=res.structured_answer,
        )

    primary = openai_provider or OpenAIProvider()
    try:
        res = primary.synthesize(user_message, pipeline_context, history=history, language=lang)
        structured = res.structured_answer or build_structured_answer(
            user_message, pipeline_context, language=lang
        )
        violation = _verify_online_synthesis_consistency(res.text, pipeline_context, structured)
        if violation is not None:
            logger.warning("Online LLM synthesis failed consistency verification (%s); falling back.", violation)
            fallback_res = offline.synthesize(
                user_message, pipeline_context, history=history, language=lang
            )
            return ProviderResult(
                text=fallback_res.text,
                provider_used=fallback_res.provider_used,
                model_used=fallback_res.model_used,
                degraded=True,
                error_type="llm_consistency_violation",
                fallback_reason=(
                    f"LLM_CONSISTENCY_FALLBACK ({violation}): Online response conflicted with grounded "
                    "SOP citations or approval controls; degraded cleanly to deterministic synthesizer."
                ),
                structured_answer=fallback_res.structured_answer,
            )
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=res.degraded,
            error_type=res.error_type,
            fallback_reason=res.fallback_reason,
            structured_answer=structured,
        )
    except (APITimeoutError, TimeoutError) as exc:
        logger.warning("Online LLM timed out (%s).", type(exc).__name__)
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type="llm_timeout",
            fallback_reason=(
                f"LLM_TIMEOUT: Upstream LLM call timed out after {settings.llm_timeout_seconds:.0f}s; "
                "degraded cleanly to deterministic offline synthesizer."
            ),
            structured_answer=res.structured_answer,
        )
    except (APIConnectionError, Exception) as exc:  # noqa: BLE001
        logger.warning("Online LLM call failed (%s: %s).", type(exc).__name__, exc)
        res = offline.synthesize(user_message, pipeline_context, history=history, language=lang)
        return ProviderResult(
            text=res.text,
            provider_used=res.provider_used,
            model_used=res.model_used,
            degraded=True,
            error_type="llm_error",
            fallback_reason=(
                "LLM_PROVIDER_ERROR: Upstream LLM synthesis unavailable; "
                "degraded cleanly to deterministic offline synthesizer."
            ),
            structured_answer=res.structured_answer,
        )
