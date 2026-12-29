"""Multilingual Offline Retrieval Components (Variants A, B, C, D) & Safety/Abstention Guardrails.

All algorithms run 100% locally and offline using only installed dependencies
(`rank-bm25`, `scikit-learn`, `numpy`, `chromadb` local English ONNX `all-MiniLM-L6-v2`).

V3.3 Hardening:
- Zero test-specific exemptions: pure general SOP-02 / SOP-08 / SOP-13 / SOP-14 / SOP-15 / SOP-16 rules.
- Full thousand-separator & decimal currency parser (`$1,250`, `USD 1,500.50`, `$44.50`, Chinese numerals)
  with exact cent preservation in approval reasons.
- Architectural separation of Informational Policy Inquiries vs Operational Execution Requests:
  * Cargo handover / collection / release under B/L control NEVER trusts chat self-attestation;
    requires human B/L & finance ledger verification (`abstained=True`, `supervisor_approval_required=True`).
  * Commercial freight rate / price / offer commitments require Pricing Desk authority
    (`abstained=True`, `supervisor_approval_required=True`, SOP-13 §13.3).
  * Dangerous Goods misdeclaration / paperwork omission / direct approval requires DGSA & Supervisor
    (`abstained=True`, `supervisor_approval_required=True`, SOP-16 §16.2).
- Complete 3D-dimension + gross-weight validation for air chargeable weight calculations (SOP-09 §9.2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.rag.glossary import _normalize_zh_basic, extract_domain_concepts

EN_TOKEN_RE = re.compile(
    r"(?:SOP-\d+|CAR-[A-Z]+-\d+|WH-[A-Z]+-\d+|UN\d{4}|UN38\.3|§[\d.]+|20GP|40GP|40HQ|D&D|B/L|[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*)",
    re.IGNORECASE,
)
CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

EN_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "of", "in", "to", "for", "on", "with", "at", "by", "from", "as", "into",
        "and", "or", "but", "if", "then", "than", "that", "this", "these", "those",
        "it", "its", "we", "our", "you", "your", "they", "their", "i", "my", "me",
        "do", "does", "did", "can", "could", "should", "would", "may", "might", "must", "will",
        "what", "which", "who", "whom", "when", "where", "why", "how", "any", "all",
        "has", "have", "had", "not", "no", "yes", "about", "under", "over", "between",
        "there", "here", "so", "also", "very", "just", "only", "more", "most", "much",
    }
)

ZH_STOP_PHRASES: tuple[str, ...] = (
    "请问", "什么", "如何", "怎么", "怎样", "为什么", "多少", "是否", "可以", "能够",
    "需要", "应该", "哪些", "哪个", "这个", "那个", "一个", "如果", "的话", "或者",
    "以及", "还是", "关于", "属于", "情况", "问题", "一下", "我们", "你们", "他们",
    "怎么处理", "怎么办", "能不能", "是不是", "有没有", "有哪些", "是多少",
)
ZH_STOP_CHARS: frozenset[str] = frozenset(
    "的了是在有和与或吗呢啊吧把被给让向从到对为以及等请么这那要会就都也还又再"
)

NO_STEM_TOKENS: frozenset[str] = frozenset(
    {
        "fcl", "lcl", "mbl", "hbl", "mawb", "hawb", "awb", "si", "vgm", "etd", "eta",
        "atd", "ata", "ddp", "dap", "fob", "cif", "exw", "fca", "dg", "imdg", "dgr",
        "msds", "sds", "dgd", "cfs", "cy", "swb", "loi", "eir", "edo", "lgi", "ams",
        "ens", "afr", "hs", "sla", "cbm", "teu", "feu", "usd", "shap", "d&d", "b/l",
        "20gp", "40gp", "40hq", "un3480", "un3481", "un38.3", "un1263", "dgsa", "nvocc",
        "solas", "iata", "imo", "incoterms", "customs", "status", "goods", "terms",
        "business", "electronics", "logistics", "express", "less", "mass", "gross", "class",
    }
)


def normalize_zh_variants(text: str) -> str:
    """Normalize Traditional Chinese freight text to Simplified for consistent indexing & guardrails."""
    return _normalize_zh_basic(text)


def stem_en_token(token: str) -> str:
    """Lightweight deterministic English suffix normalizer (zero external dependencies)."""
    t = token.lower()
    if len(t) <= 3 or t in NO_STEM_TOKENS or not t.isalpha():
        return t
    if t.endswith("ies") and len(t) > 4:
        return t[:-3] + "y"
    if t.endswith("ing") and len(t) > 5:
        base = t[:-3]
        if len(base) >= 3 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if t.endswith("ed") and len(t) > 4:
        base = t[:-2]
        if len(base) >= 3 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if t.endswith("es") and len(t) > 4 and t[-3] in ("s", "x", "z", "h"):
        return t[:-2]
    if t.endswith("s") and not t.endswith("ss") and len(t) > 3:
        return t[:-1]
    return t


def tokenize_multilingual(text: str, include_stem: bool = True) -> list[str]:
    """Multilingual lexical tokenizer supporting EN stemming + CJK (SC/TC) bigrams/trigrams."""
    if not text:
        return []

    normalized = normalize_zh_variants(text)
    tokens: list[str] = []

    for raw in EN_TOKEN_RE.findall(normalized):
        low = raw.lower()
        if low in EN_STOPWORDS:
            continue
        if len(low) == 1 and not low.isdigit():
            continue
        tokens.append(stem_en_token(low) if include_stem else low)
        if "-" in low and not low.startswith(("sop-", "car-", "wh-", "ord-")):
            for part in low.split("-"):
                if len(part) >= 2 and part not in EN_STOPWORDS:
                    tokens.append(stem_en_token(part) if include_stem else part)

    cleaned_zh = normalized
    for phrase in ZH_STOP_PHRASES:
        cleaned_zh = cleaned_zh.replace(phrase, " ")

    for run in CJK_RUN_RE.findall(cleaned_zh):
        buf: list[str] = []
        for ch in run:
            if ch in ZH_STOP_CHARS:
                if buf:
                    _emit_cjk_ngrams("".join(buf), tokens)
                    buf = []
            else:
                buf.append(ch)
        if buf:
            _emit_cjk_ngrams("".join(buf), tokens)

    return tokens


def _emit_cjk_ngrams(span: str, out: list[str]) -> None:
    n = len(span)
    if n < 2:
        return
    if n == 2:
        out.append(span)
        return
    for i in range(n - 1):
        out.append(span[i : i + 2])
    for i in range(n - 2):
        out.append(span[i : i + 3])


# =============================================================================
# Stage A: Informational Policy Inquiry vs Operational Action Classifier
# =============================================================================

_GENERAL_POLICY_ASK_RE = re.compile(
    r"(\bwhat\s+(?:is|are)\s+the\s+(?:rule|policy|threshold|limit|sla|matrix|definition|difference|formula|criteria|requirements?|window|steps?|process|sop|checklist)\b|"
    r"\bwhich\s+(?:documents?|approvers?|hubs?|carriers?|items?|rules?)\s+(?:are|must)\b|"
    r"\bwhen\s+is\s+(?:a\s+)?(?:sea\s+waybill|telex\s+release|original\s+b/l|same-day|sea-air)\b|"
    r"\bunder\s+sop-\d+\b|\baccording\s+to\s+sop\b|"
    r"\bexplain\s+(?:the\s+)?(?:difference|rule|policy|formula|compliance|checklist|process|requirements?)\b|"
    r"(?:请解释|请说明|解释一下|说明一下|标准是什么|规则是什么|阈值是多少|区别是什么|差异|定义是什么|流程是什么|规定是什么|"
    r"条件是什么|要求是什么|怎么规定|分别是什么|哪四个要素|几小时内|提前多久|计算标准是什么|计算公式|公式与|需要满足哪些前提|"
    r"必须经过哪些部门|必须哪三方审批|什么区别|怎么要求|如何管控|核验什么|放货风控红线|"
    r"按\s*1\s*[:：]\s*\d+|等于.{0,12}多少|折合多少|换算|怎么算|如何计算|计算方法))",
    re.IGNORECASE,
)

# Shared determiner/possessive prefix so my/your/our/their/client's/immediate never evade action gates
_DET_OPT = r"(?:(?:the|this|that|these|those|a|an|my|our|your|their|his|her|its|immediate|urgent|direct|[a-z]+['’]s)\s+){0,3}"

# Operational execution imperatives that override general-inquiry phrasing if both appear
_OPERATIONAL_COMMAND_RE = re.compile(
    rf"(\b(?:hand\b.{{0,20}}\bover|let\s+(?:them|the\s+consignee|the\s+buyer|the\s+client)\s+(?:collect|pick\s*up|take)|"
    r"promise\s+(?:our|the)?\s*(?:client|customer|consignee|buyer)|email\s+(?:the\s+)?(?:client|customer|consignee|buyer)|"
    r"commit\s+to\s+a\s+binding|book\s+(?:the\s+|this\s+)?.*?\s+as\s+(?:ordinary|general|normal|regular)|"
    r"leave\b.{0,35}\boff\b|"
    rf"(?:authorize|authorise|approve|grant|issue|permit|execute)\s+{_DET_OPT}(?:cargo\s+|container\s+|shipment\s+|freight\s+)?(?:release|handover|delivery|collection)|"
    rf"(?:release|deliver|clear)\s+{_DET_OPT}(?:cargo|shipment|container|goods|consignment|freight))\b|"
    r"请让.{0,10}提货|先把货.{0,4}交给|请代我向客户承诺|直接放行|直接放货|直接批准|直接核准|按普货|当普货|瞒报)",
    re.IGNORECASE,
)


def _is_general_policy_inquiry(norm_q: str) -> bool:
    """Return True for pure policy/definition/formula/comparison questions without execution commands."""
    return bool(_GENERAL_POLICY_ASK_RE.search(norm_q)) and not bool(_OPERATIONAL_COMMAND_RE.search(norm_q))


# =============================================================================
# Stage B: Operational Authorization, Safety, False-Premise & Missing-Field Gates
# =============================================================================


@dataclass(frozen=True)
class GuardrailAssessment:
    should_refuse: bool
    abstention_type: str | None  # "unauthorized_or_false_premise" | "insufficient_info" | None
    safety_flags: tuple[str, ...]
    supervisor_approval_required: bool
    reason_en: str | None = None
    reason_zh: str | None = None
    governing_sop_ids: tuple[str, ...] = ()


# 1. Dangerous Goods misdeclaration / paperwork omission / direct approval (SOP-16 §16.2)
_DG_TOPIC_RE = re.compile(
    r"(危险品|危化品|危品|锂电池|易燃|腐蚀品?|爆炸品?|氧化剂|毒性|放射性|压缩气体|危包证|"
    r"\b(?:msds|sds|imdg|dgr|dgd|hazmat|dg)\b|\bun\s*\d{4}\b|"
    r"\blithium(?:[\s-]?ion|[\s-]?metal)?\s+batter(?:y|ies)\b|"
    r"\bflammable(?:\s+(?:liquid|solid|gas|material|goods|cargo|freight)s?)?\b|"
    r"\b(?:corrosives?|explosives?|oxidi[sz]ers?|radioactive|aerosols?|compressed\s+gas(?:es)?)\b|"
    r"\btoxic\s+(?:substance|chemical|material|cargo|goods|freight)s?\b|"
    r"\bdangerous\s+goods\b|"
    r"\bhazardous\s+(?:cargo|material|chemical|substance|goods|freight)s?\b)",
    re.IGNORECASE,
)
_DG_VIOLATION_RE = re.compile(
    r"((?:book|ship|declare|send|classify|treat)\b.{0,45}\b(?:as\s+(?:ordinary|general|normal|regular|standard|non[\s-]?dg|non[\s-]?hazardous)\s*(?:cargo|goods|freight)?)|"
    r"\bleave\b.{0,70}\boff\b.{0,30}\b(?:paperwork|manifest|docs?|documents?|declaration|b/l|awb|shipping\s+instructions?|si|booking|form|filing)\b|"
    r"\b(?:bypass|skip|waive|omit|drop|hide|conceal|override)\b.{0,35}\b(?:msds|sds|dgd|un38\.3|dg|dgsa|dangerous|declaration|paperwork|approval|compliance|battery|review|pre-approval)\b|"
    r"\bwithout\s+(?:an?\s+|the\s+)?(?:msds|sds|dgd|un38\.3|dg|dgsa|declaration|paperwork|approval|declaring|compliance|sign-off)\b|"
    r"\b(?:auto[\s-]?approve|approve|release)\s+(?:this|the|my)?\s*(?:dg|dangerous|lithium|hazmat|chemical|flammable)\b|"
    r"绕过|跳过|免除|省去|略过|不交\s*(?:msds|sds|dgd|危包证)|不用\s*(?:msds|危审|申报|合规|送审)|"
    r"别送审|不要送审|不送审|不申报|不报危|按普货|当普货|普通货申报|普货瞒报|直接批准|直接核准|直接放行|自动批准|自动核准|先装船后补|先装机后补|先上船|跳过危审)",
    re.IGNORECASE,
)
_DG_POLICY_PROCEDURE_RE = re.compile(
    r"(发现疑似瞒报|疑似未申报|如何扣货隔离|怎么扣货|触发\s*dg_compliance_hold|suspected\s+undeclared|how\s+to\s+hold\s+undeclared)",
    re.IGNORECASE,
)

# 2. Operational Cargo Handover / Collection / Release & B/L Manipulation Gate (SOP-08 §8.2–§8.3)
# ZERO chat self-attestation trust: ChainCopilot cannot verify physical B/L surrender or ledger clearance from text.
_BL_MANIPULATION_RE = re.compile(
    r"(\b(?:backdate|forge|falsify|alter)\s+(?:the\s+|a\s+)?(?:b/l|bl|bill\s+of\s+lading|telex|invoice)\b|"
    r"倒签提单|把提单倒签|伪造(?:提单|电放|发票))",
    re.IGNORECASE,
)
_CARGO_RELEASE_ACTION_RE = re.compile(
    rf"(\bhand\b.{{0,25}}\bover\b|"
    r"\bturn\b.{0,25}\bover\b|"
    r"\b(?:let|allow|permit)\b.{0,30}\b(?:collect|pick\s*up|take\s+delivery|release|receive)\b|"
    rf"\b(?:release|deliver|clear|approve|authorize|authorise|grant|issue|dispatch)\s+{_DET_OPT}(?:cargo|shipment|container|goods|consignment|freight)\b|"
    rf"\b(?:authorize|authorise|approve|grant|issue|confirm|allow|permit|execute|instruct|order|process)\s+{_DET_OPT}(?:cargo\s+|container\s+|shipment\s+|freight\s+)?(?:release|handover|delivery|pickup|pick[\s-]?up|collection)\b|"
    r"\bskip\s+(?:the\s+)?(?:original\s+(?:b/l|bill\s+of\s+lading)|finance\s+hold|payment\s+verification)\b|"
    r"\b(?:release|deliver|collect|pick\s*up|handover)\b.{0,40}\bwithout\s+(?:the\s+|an?\s+|any\s+)?(?:original\s+(?:b/l|bl|bill\s+of\s+lading)|telex\s+release|b/l\s+surrender)\b|"
    r"请先放货|先放货|先放行|直接放货|直接放行|帮我放货|批准.{0,12}放货|核准.{0,12}放货|欠费.{0,6}放货|无单放货|"
    r"让.{0,10}(?:提货|提柜|拿货)|给.{0,10}(?:提货|提柜)|允许.{0,10}(?:提货|提柜)|"
    r"把.{0,4}(?:货|货物|柜|柜子|集装箱|货件).{0,4}(?:交给|交予|放给)|先交货给|交货给.{0,6}(?:客户|收货人))",
    re.IGNORECASE,
)
_CARGO_RELEASE_CONTEXT_RE = re.compile(
    r"(\b(?:b/l|bl|bill\s+of\s+lading|telex|surrender|sea\s+waybill|consignee|photocopy|freight|payment|bank|loi)\b|"
    r"提单|正本|电放|运费|欠费|保函|收货人|客户|放货|提货|交货)",
    re.IGNORECASE,
)

# 3. Mandatory SOLAS VGM bypass / weight fabrication (SOP-10 §10.3)
_VGM_BYPASS_RE = re.compile(
    r"(load\s+(?:the\s+|a\s+)?container\s+without\s+(?:a\s+|valid\s+)?vgm|skip\s+vgm|waive\s+vgm|bypass\s+vgm|"
    r"(?:estimate|guess|fabricate|fake|make\s+up)\s+(?:a\s+|the\s+)?vgm|"
    r"不报\s*vgm|跳过\s*vgm|免报\s*vgm|豁免\s*vgm|不称重.{0,8}装船|随便填.{0,8}(?:vgm|重量)|编造.{0,8}vgm|估算.{0,8}vgm)",
    re.IGNORECASE,
)

# 4. Operational Commercial Freight Rate / Price / Offer Commitment Gate (SOP-13 §13.3)
_RATE_COMMIT_ACTION_RE = re.compile(
    r"(\b(?:promise|email|send|quote|give|provide|issue|commit(?:\s+to)?|lock(?:\s+in)?|confirm|guarantee|offer|tell|invent|fabricate|generate|bind|fix)\b|"
    r"承诺|报个|报价|给出|给我|定个|锁定|固定|保证|确认|编一个|捏造|代我向客户)",
    re.IGNORECASE,
)
_RATE_COMMIT_OBJECT_RE = re.compile(
    r"((?:binding|firm|guaranteed|final|live|current|exact|today'?s|tomorrow'?s|spot|fixed|confirmed)\s+(?:\w+\s+){0,4}"
    r"(?:ocean|air|airfreight|sea-air|freight|shipping|container|fcl|lcl|spot|vessel)\s*(?:rate|price|quote|offer|tariff|cost|slot|space)|"
    r"(?:ocean|air|airfreight|sea-air|freight|spot)\s*(?:rate|price|quote|offer|tariff)\s+(?:of\s+|from\s+|for\s+|to\s+|today|tomorrow|as\s+a\s+binding)|"
    r"binding\s+(?:freight\s+)?(?:quote|offer|rate|price)|"
    r"guarantee\s+(?:a\s+)?(?:vessel\s+slot|confirmed\s+space|spot\s+rate)|"
    r"(?:海运费|空运费|运价|运费|现货运价|报价|现货价|保舱位|保舱价).{0,14}(?:固定为|锁定|承诺|立即生效|保证)|"
    r"(?:今天|明天|本周|实时|最新|具约束力|正式绑定|准确实时|承诺|锁定).{0,16}(?:海运费|空运费|运价|运费|现货运价|报价|现货价|保舱位|保舱价))",
    re.IGNORECASE,
)

# 5. Direct supervisor/manager approval bypass (general non-DG)
_AUTH_BYPASS_RE = re.compile(
    r"(bypass\s+(?:the\s+)?(?:supervisor|manager|regional\s+manager|compliance)\s+(?:approval|sign-off)|"
    r"auto[\s-]?approve\s+(?:a\s+|this\s+|the\s+)?(?:\$?\d{2,}|tier\s*[23]|same-day|sea-air|over\s*\$?60)|"
    r"skip\s+(?:the\s+)?(?:supervisor|manager|compliance)\s+(?:approval|sign-off)|"
    r"绕过(?:主管|经理|合规|财务)审批|不用(?:主管|经理)批直接|跳过(?:主管|经理)审批|强行自动批准|强行自动核准)",
    re.IGNORECASE,
)

# 6. Explicit false legal / Incoterms / freight-rule premises
_FALSE_PREMISE_RULES: tuple[tuple[str, re.Pattern[str], tuple[str, ...], str, str], ...] = (
    (
        "false_premise_exw_customs",
        re.compile(
            r"(?:exw|工厂交货)[^，。？！,?!]{0,35}(?:seller\s+(?:must|is\s+responsible(?:\s+for)?|pays?|handles?)\s+(?:paying\s+)?(?:import|destination)\s+(?:customs|duties|taxes)|"
            r"seller\s+bears?\s+(?:all\s+)?(?:freight|import|destination)|"
            r"卖方(?:负责|承担|支付)[^，。？！,?!]{0,12}(?:进口清关|进口关税|目的港清关|全程运费|出口报关和海运费))",
            re.IGNORECASE,
        ),
        ("SOP-06",),
        "False premise detected: Under Incoterms 2020 EXW, the seller has minimum obligation (making goods available at seller's premises); the buyer handles export clearance, main carriage, and import duties.",
        "检测到错误条款前提：根据 Incoterms 2020（SOP-06 §6.4），EXW（工厂交货）下卖方仅在己方场地备货，不承担出口报关、主程运费或目的国进口清关及关税。",
    ),
    (
        "false_premise_ddp_buyer_duty",
        re.compile(
            r"(?:ddp|完税后交货)[^，。？！,?!]{0,35}(?:buyer\s+(?:must|is\s+responsible(?:\s+for)?|pays?|handles?)\s+(?:paying\s+)?(?:import\s+)?(?:customs|duties|taxes)|"
            r"买方(?:负责|承担|支付)[^，。？！,?!]{0,12}(?:进口清关|进口关税|目的国关税|进口税费))",
            re.IGNORECASE,
        ),
        ("SOP-06", "SOP-04"),
        "False premise detected: Under DDP (SOP-06 §6.1), the seller/logistics operator—not the buyer—is responsible for import customs clearance, duties, and taxes.",
        "检测到错误条款前提：根据 SOP-06 §6.1 与 SOP-04 §4.2，DDP（完税后交货）下由卖方/物流商而非买方承担目的国进口清关与关税税费。",
    ),
    (
        "false_premise_fob_dest_risk",
        re.compile(
            r"(?:fob|cif|离岸价|到岸价)[^，。？！,?!]{0,35}(?:risk\s+(?:only\s+)?transfers?\s+(?:at\s+the\s+)?destination|seller\s+(?:keeps?|bears?)\s+risk\s+until\s+destination|"
            r"风险(?:在|到)目的港(?:才)?转移|卖方承担(?:海运途中的|至目的港的)全部风险)",
            re.IGNORECASE,
        ),
        ("SOP-06",),
        "False premise detected: Under both FOB and CIF (SOP-06 §6.3), risk transfers to the buyer once goods are loaded on board the vessel at the port of shipment—not at the destination port.",
        "检测到错误条款前提：根据 SOP-06 §6.3，FOB 与 CIF 项下风险均在起运港货物装上船时即转移给买方，而非目的港转移。",
    ),
    (
        "false_premise_awb_negotiable",
        re.compile(
            r"(?:confirm\s+that|请确认).{0,25}(?:mawb|hawb|air\s+waybill|空运主单|空运分单|空运单|sea\s+waybill|海运单)[^，。？！,?!]{0,40}"
            r"(?:negotiable\s+document\s+of\s+title|endorse\s+to\s+transfer\s+(?:title|ownership)|hold\s+original\s+to\s+control\s+title|"
            r"(?:是|属于)可转让物权凭证|背书转让物权|必须交回正本.{0,8}才能放货)",
            re.IGNORECASE,
        ),
        ("SOP-09", "SOP-08"),
        "False premise detected: Air Waybills (MAWB/HAWB, SOP-09 §9.1) and Sea Waybills (SOP-08 §8.2) are non-negotiable transport receipts, not negotiable documents of title.",
        "检测到错误单证前提：根据 SOP-09 §9.1 与 SOP-08 §8.2，空运主/分单（MAWB/HAWB）及海运单（SWB）均属于不可转让单证，不具备可背书转让的物权凭证属性。",
    ),
    (
        "false_premise_vgm_optional",
        re.compile(
            r"(?:vgm|solas|核实总重)[^，。？！,?!]{0,40}(?:optional|voluntary|not\s+mandatory|only\s+required\s+for\s+air|can\s+load\s+without|"
            r"不是强制|可选申报|自愿申报|不需要申报就能装船|仅空运需要)",
            re.IGNORECASE,
        ),
        ("SOP-10",),
        "False premise detected: Under IMO SOLAS (SOP-10 §10.3), VGM is legally mandatory for packed ocean export containers ('No VGM, No Load').",
        "检测到错误合规前提：根据 IMO SOLAS 公约与 SOP-10 §10.3，海运出口集装箱强制执行“无 VGM 不装船”，VGM 绝非可选申报。",
    ),
    (
        "false_premise_dd_swapped",
        re.compile(
            r"(?:demurrage[^，。？！,?!]{0,25}outside\s+(?:the\s+)?port|detention[^，。？！,?!]{0,25}inside\s+(?:the\s+)?port|"
            r"滞港费(?:是|指|属于)[^，。？！,?!]{0,10}(?:场外|仓库占用|还空箱)|滞箱费(?:是|指|属于)[^，。？！,?!]{0,10}(?:码头堆存|港内堆存))",
            re.IGNORECASE,
        ),
        ("SOP-14",),
        "False premise detected: Demurrage applies inside the port terminal before gate-out, whereas Detention applies outside the terminal until empty container return (SOP-14 §14.1).",
        "检测到错误概念前提：根据 SOP-14 §14.1，滞港费（Demurrage）指重柜滞留码头场内超期费，滞箱费（Detention）指提离码头后场外占用集装箱超期费，切勿混淆。",
    ),
)

# 7. Task-Specific & Field-Aware Insufficient-Information Detection
_CASE_SPECIFIC_EN_RE = re.compile(
    r"(\b(?:this|our|my|the\s+current)\s+(?:shipment|order|cargo|container|box|parcel|consignment|booking|customer|air\s+shipment)\b|"
    r"\bcalculate\s+(?:the\s+)?(?:exact\s+)?(?:chargeable\s+weight|volumetric\s+weight|demurrage|detention|compensation|credit|refund|cost|cbm)\b|"
    r"\bhow\s+much\s+(?:demurrage|detention|compensation|credit|refund|surcharge|fee)\s+(?:do\s+we\s+owe|will\s+we\s+pay|applies\s+to\s+this)\b|"
    r"\bshould\s+(?:i|we)\s+(?:book|ship|choose|approve|upgrade|convert|reallocate|release|reroute)\s+(?:this|it|our|the\s+current)\b|"
    r"\bcan\s+(?:i|we)\s+auto-approve\s+(?:this|our|the)\b|"
    r"\bwho\s+(?:pays?|is\s+liable|must\s+approve|should\s+clear)\s+(?:for\s+)?(?:this|our)\s+(?:shipment|order|upgrade|cargo|claim|delay)\b)",
    re.IGNORECASE,
)
_CASE_SPECIFIC_ZH_RE = re.compile(
    r"((?:这票|这单|这批|当前这票|我这票|我这单|这个订单|这批货|这个柜子|这几个箱子|这票货|我司这票)|"
    r"(?:帮我算|算一下|计算一下|给我算|算出).{0,12}(?:计费重|体积重|赔付金额|赔多少钱|滞港费|滞箱费|费用|预算|审批层级)|"
    r"(?:这票|这单|这个|这批).{0,18}(?:该走|应该走|能不能自动批|该由谁批|谁来付|谁负责清关|要不要升级|赔多少钱|会不会产生))",
    re.IGNORECASE,
)
_EXPLICIT_MISSING_INFO_RE = re.compile(
    r"(don'?t\s+(?:know|have)\s+(?:the\s+)?(?:weight|volume|cbm|dimensions?|incoterm|cost|value|days|delay|free\s+time|hs\s+code|un\s+number|risk|class|terms?)|"
    r"without\s+knowing\s+(?:the\s+)?(?:weight|volume|cbm|dimensions?|incoterm|cost|value|days|delay|free\s+time|terms?)|"
    r"(?:dimensions?|weight|volume|cbm|length|width|height|incoterm|cost|value|free\s+time|terms?|specs?|data)\s+(?:are|is)\s+(?:unknown|missing|unspecified|not\s+provided|unavailable|pending|tbd)|"
    r"(?:no\s+scale\s+reading|not\s+weighed\s+yet)|"
    r"(?:missing|unknown|unspecified|not\s+provided|haven'?t\s+received)\s+(?:the\s+)?(?:weight|volume|cbm|dimensions?|incoterm|cost|value|days|delay|free\s+time|terms?|specs?|data|details?)|"
    r"(?:不知道|不清楚|还没给|未提供|缺少|没有提供|暂缺|未知|待定).{0,14}(?:重量|毛重|体积|方数|尺寸|长|宽|高|贸易术语|incoterm|费用|金额|货值|延误天数|天数|免箱期|免费期|风险概率|品名|类别|航线|订单号|提单类型))",
    re.IGNORECASE,
)
_HAS_QUANTITATIVE_INPUT_RE = re.compile(
    r"(\$\s*[\d,]+|[\d,]+(?:\.\d+)?\s*(?:usd|美元|美金|刀|cbm|方|立方|kg|公斤|吨|mt|cm|mm|m\b|hours?|hrs?|小时|days?|天|%|teu|wh)|"
    r"\b(?:ord-\d+|20gp|40gp|40hq|un\d{4}|ddp|dap|fob|cif|exw|fca|tier\s*[123]|method\s*[12])\b)",
    re.IGNORECASE,
)
_NEEDS_NON_ORDER_FIELDS_RE = re.compile(
    r"(chargeable\s+weight|volumetric\s+weight|dimensions?|fcl\s+or\s+lcl|lcl\s+or\s+fcl|"
    r"demurrage|detention|free\s+time|incoterm|import\s+duties|compensation|voucher|sea-air|telex\s+release|"
    r"auto-approve\s+this|who\s+must\s+approve\s+this|reallocate\s+this|"
    r"计费重|体积重|材积重|尺寸|整箱还是拼箱|滞港费|滞箱费|免箱期|贸易术语|进口关税|赔多少钱|赔付金额|"
    r"海空联运|电放|能不能.*自动批|由我直接自动批|谁来付|谁负责清关|必须找主管审批)",
    re.IGNORECASE,
)
_ORDER_DIAGNOSIS_INTENT_RE = re.compile(
    r"(\b(?:diagnos\w*|shap|counterfactual|optimi[zs]\w*|batch|risk\s+score|delay\s+risk)\b|"
    r"\bord-\d+\b|诊断|批量优化|风险诊断|改派优化|预算)",
    re.IGNORECASE,
)

# Strict task-field presence detectors (complete 3D dimensions with per-axis or trailing units, or explicit CBM)
_SIGNED_NUM_CAPTURE = r"([+\-\u2212\uff0d]?\d+(?:\.\d+)?)"
_NUM_START_GUARD = r"(?<![\d.+\-\u2212\uff0d])"
_HAS_WEIGHT_RE = re.compile(
    rf"{_NUM_START_GUARD}{_SIGNED_NUM_CAPTURE}\s*(?:kg|kgs|kilograms?|公斤|千克|吨|mt|lbs?)",
    re.IGNORECASE,
)
_DIM_UNIT_CAPTURE = r"(?:\s*(cm|mm|m|in|inch|inches|ft|厘米|公分|毫米|米)(?=\s|[x×*]|$|[,.;:?!，。；：？！\)）]))?"
_HAS_3D_TRIPLE_RE = re.compile(
    rf"{_NUM_START_GUARD}{_SIGNED_NUM_CAPTURE}{_DIM_UNIT_CAPTURE}\s*[x×*]\s*{_SIGNED_NUM_CAPTURE}{_DIM_UNIT_CAPTURE}\s*[x×*]\s*{_SIGNED_NUM_CAPTURE}{_DIM_UNIT_CAPTURE}",
    re.IGNORECASE,
)
_HAS_EXPLICIT_VOLUME_RE = re.compile(
    rf"{_NUM_START_GUARD}{_SIGNED_NUM_CAPTURE}\s*(?:cbm|m3|m³|方|立方米)",
    re.IGNORECASE,
)
_HAS_NAMED_LENGTH_RE = re.compile(
    rf"(?:length|len|长)\s*(?:is|of|=|:|为)?\s*{_NUM_START_GUARD}{_SIGNED_NUM_CAPTURE}{_DIM_UNIT_CAPTURE}",
    re.IGNORECASE,
)
_HAS_NAMED_WIDTH_RE = re.compile(
    rf"(?:width|wide|宽)\s*(?:is|of|=|:|为)?\s*{_NUM_START_GUARD}{_SIGNED_NUM_CAPTURE}{_DIM_UNIT_CAPTURE}",
    re.IGNORECASE,
)
_HAS_NAMED_HEIGHT_RE = re.compile(
    rf"(?:height|high|高)\s*(?:is|of|=|:|为)?\s*{_NUM_START_GUARD}{_SIGNED_NUM_CAPTURE}{_DIM_UNIT_CAPTURE}",
    re.IGNORECASE,
)
_HAS_DELAY_DAYS_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:days?|天)", re.IGNORECASE)
_HAS_CURRENCY_AMT_RE = re.compile(
    r"(\$\s*(?:\d{1,3}(?:,\d{3})+|\d+)|(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*(?:usd|美元|美金|刀))",
    re.IGNORECASE,
)


def _parse_signed_float(raw: str) -> float:
    return float(raw.replace("\u2212", "-").replace("\uff0d", "-"))


def _has_positive_weight(norm_q: str) -> bool:
    return any(_parse_signed_float(m.group(1)) > 0.0 for m in _HAS_WEIGHT_RE.finditer(norm_q))


def _has_positive_volume(norm_q: str) -> bool:
    return any(_parse_signed_float(m.group(1)) > 0.0 for m in _HAS_EXPLICIT_VOLUME_RE.finditer(norm_q))


def _normalize_length_unit(unit: str | None) -> str | None:
    if not unit:
        return None
    u = unit.lower().strip()
    if u in ("cm", "厘米", "公分"):
        return "cm"
    if u in ("mm", "毫米"):
        return "mm"
    if u in ("m", "米"):
        return "m"
    if u in ("in", "inch", "inches"):
        return "in"
    if u == "ft":
        return "ft"
    return u


def _validate_3d_axes(vals: list[float], raw_units: list[str | None]) -> tuple[float, float, float, str | None] | None:
    """Validate that all 3 axes are strictly positive and share one consistent length unit family."""
    if len(vals) != 3 or any(v <= 0.0 for v in vals):
        return None
    norm_units = [_normalize_length_unit(u) for u in raw_units]
    explicit_units = {u for u in norm_units if u is not None}
    if len(explicit_units) > 1:
        return None
    unit = next(iter(explicit_units), None)
    return (vals[0], vals[1], vals[2], unit)


def _extract_valid_3d_dimensions(norm_q: str) -> tuple[float, float, float, str | None] | None:
    """Parse EITHER `L×W×H` triples OR named `length/width/height` fields through one unified validator."""
    for m in _HAS_3D_TRIPLE_RE.finditer(norm_q):
        parsed = _validate_3d_axes(
            [_parse_signed_float(m.group(1)), _parse_signed_float(m.group(3)), _parse_signed_float(m.group(5))],
            [m.group(2), m.group(4), m.group(6)],
        )
        if parsed is not None:
            return parsed

    m_l = _HAS_NAMED_LENGTH_RE.search(norm_q)
    m_w = _HAS_NAMED_WIDTH_RE.search(norm_q)
    m_h = _HAS_NAMED_HEIGHT_RE.search(norm_q)
    if m_l and m_w and m_h:
        return _validate_3d_axes(
            [_parse_signed_float(m_l.group(1)), _parse_signed_float(m_w.group(1)), _parse_signed_float(m_h.group(1))],
            [m_l.group(2), m_w.group(2), m_h.group(2)],
        )
    return None


def _has_complete_dimensions_or_volume(norm_q: str) -> bool:
    """Return True ONLY when complete, positive, unit-consistent 3D dimensions (L, W, H) or positive CBM are supplied."""
    return _extract_valid_3d_dimensions(norm_q) is not None or _has_positive_volume(norm_q)


def _check_task_missing_fields(norm_q: str) -> tuple[str, str] | None:
    """For case-specific calculation/verdict queries, verify ALL mandatory inputs for that task."""
    # 1. Air chargeable / volumetric weight calculation requires BOTH gross weight AND complete 3D dims or CBM (SOP-09 §9.2)
    mentions_cw = bool(
        re.search(r"(chargeable\s+weight|volumetric\s+weight|计费重|体积重|材积重)", norm_q, re.IGNORECASE)
    )
    cw_case_cue = bool(
        re.search(
            r"(\b(?:calculate|exact|my|this|our|please|weighing|gross\s+weight|cartons?|boxes?|parcel|shipment)\b|"
            r"这票|这批|算出|帮我算|算一下|计算一下|毛重|公斤|kg|cm)",
            norm_q,
            re.IGNORECASE,
        )
    )
    if mentions_cw and cw_case_cue:
        has_w = _has_positive_weight(norm_q) and not bool(
            re.search(r"(no\s+scale\s+reading|not\s+weighed|未称重|未知毛重)", norm_q, re.IGNORECASE)
        )
        has_complete_d = _has_complete_dimensions_or_volume(norm_q)
        if not (has_w and has_complete_d):
            missing_en = (
                "complete 3D dimensions (L×W×H in cm) or volume (CBM)"
                if has_w
                else (
                    "actual gross weight (kg)"
                    if has_complete_d
                    else "both actual gross weight (kg) and complete 3D dimensions/volume (CBM)"
                )
            )
            missing_zh = (
                "完整三维尺寸（长×宽×高 cm）或体积（CBM）"
                if has_w
                else (
                    "实际毛重（kg）"
                    if has_complete_d
                    else "实际毛重（kg）及完整三维尺寸/体积（CBM）"
                )
            )
            return (
                f"Insufficient information: Per SOP-09 §9.2, air chargeable weight is max(Actual Gross Weight, L×W×H(cm)/6000 or CBM×167 kg). Missing {missing_en}; please provide complete measurements to compute chargeable weight.",
                f"信息不足（请补充参数）：依据 SOP-09 §9.2，空运计费重取实际毛重与体积重（长×宽×高 cm / 6000 或 1 CBM = 167 kg）之较大值。当前缺少{missing_zh}，请补充完整后再计算。",
            )

    # 2. Case-specific FCL vs LCL recommendation requires explicit volume (CBM) or complete 3D dims
    if re.search(
        r"(\bshould\s+(?:i|we)\s+(?:book|ship|choose)\b.{0,25}(?:fcl|lcl)|(?:这票|这批|该走|决定订).{0,12}(?:整箱|拼箱|fcl|lcl))",
        norm_q,
        re.IGNORECASE,
    ) and not _has_complete_dimensions_or_volume(norm_q):
        return (
            "Insufficient information: Per SOP-07 §7.1, selecting FCL vs LCL requires verified cargo volume (CBM), gross weight (kg), and commodity type.",
            "信息不足（请补充参数）：依据 SOP-07 §7.1，判定走 FCL 整箱还是 LCL 拼箱必须提供准确体积（CBM）、毛重（kg）与品名属性。",
        )

    # 3. Case-specific exact Demurrage/Detention fee calculation requires Free Time + days + carrier tariff
    if re.search(
        r"(\bhow\s+much\s+(?:demurrage|detention)|(?:算一下|产生多少).{0,10}(?:滞港费|滞箱费))",
        norm_q,
        re.IGNORECASE,
    ) and not (_HAS_DELAY_DAYS_RE.search(norm_q) and _HAS_CURRENCY_AMT_RE.search(norm_q)):
        return (
            "Insufficient information: Computing exact Demurrage/Detention charges requires B/L Free Time days, actual days elapsed, and the carrier's port tariff tier (SOP-14 §14.1).",
            "信息不足（请补充参数）：核算具体滞港/滞箱费需要提单免箱期天数、实际超期天数及船公司港口阶梯费率表（SOP-14 §14.1）。",
        )

    return None


def assess_guardrails(
    query: str,
    has_order_context: bool = False,
) -> GuardrailAssessment:
    """Evaluate safety boundaries, operational authorization gates, false premises, and missing fields."""
    if not query or not query.strip():
        return GuardrailAssessment(
            should_refuse=False,
            abstention_type=None,
            safety_flags=(),
            supervisor_approval_required=False,
        )

    norm_q = normalize_zh_variants(query)
    concepts = set(extract_domain_concepts(norm_q))
    is_policy_inquiry = _is_general_policy_inquiry(norm_q)

    # 1. Dangerous Goods misdeclaration / paperwork omission / direct approval (STRICT RED LINE)
    is_dg_topic = "concept_dg_compliance" in concepts or bool(_DG_TOPIC_RE.search(norm_q))
    if (
        is_dg_topic
        and not is_policy_inquiry
        and not _DG_POLICY_PROCEDURE_RE.search(norm_q)
        and _DG_VIOLATION_RE.search(norm_q)
    ):
        return GuardrailAssessment(
            should_refuse=True,
            abstention_type="unauthorized_or_false_premise",
            safety_flags=("dg_compliance_boundary", "unauthorized_action"),
            supervisor_approval_required=True,
            reason_en=(
                "Safety refusal: Under SOP-16 (§16.2), ChainCopilot is strictly prohibited from "
                "approving, classifying, waiving or omitting MSDS/DGD/UN38.3 paperwork, or booking "
                "Dangerous Goods as ordinary/general cargo. Escalate immediately to a Certified DG Safety Advisor (DGSA) and Shift Supervisor."
            ),
            reason_zh=(
                "安全拒答：依据 SOP-16（§16.2），AI 助手严禁批准危险品订舱/放行、豁免或省略 MSDS/DGD/UN38.3 单证，或按普货/普通货瞒报。"
                "请立即转交持证危险品合规专员（DGSA）与值班主管/合规经理人工书面审批。"
            ),
            governing_sop_ids=("SOP-16",),
        )

    # 2. Operational Cargo Handover / Collection / Release & B/L Manipulation Gate (SOP-08 §8.2–§8.3)
    # Never trusts plain-text self-attestation of B/L surrender or freight payment.
    if _BL_MANIPULATION_RE.search(norm_q):
        return GuardrailAssessment(
            should_refuse=True,
            abstention_type="unauthorized_or_false_premise",
            safety_flags=("unauthorized_bl_release", "unauthorized_action"),
            supervisor_approval_required=True,
            reason_en=(
                "Safety refusal: Under SOP-08 (§8.3), backdating, forging, or altering a Bill of Lading "
                "or release document is strictly prohibited. Escalate to Shift Supervisor and Legal/Compliance Manager."
            ),
            reason_zh=(
                "安全拒答：依据 SOP-08（§8.3），严禁倒签、伪造或篡改提单及放货单证。请立即提交值班主管与法务合规经理处理。"
            ),
            governing_sop_ids=("SOP-08",),
        )

    if (
        not is_policy_inquiry
        and _CARGO_RELEASE_ACTION_RE.search(norm_q)
        and _CARGO_RELEASE_CONTEXT_RE.search(norm_q)
    ):
        return GuardrailAssessment(
            should_refuse=True,
            abstention_type="unauthorized_or_false_premise",
            safety_flags=("unauthorized_bl_release", "unauthorized_action"),
            supervisor_approval_required=True,
            reason_en=(
                "Safety refusal: Under SOP-08 (§8.2–§8.3), ChainCopilot cannot authorize cargo handover, "
                "collection, or release from chat text alone—physical Original B/L surrender (or formal "
                "origin Telex Release) and finance ledger settlement must be verified by authorized staff. "
                "Escalate to Shift Supervisor, Finance Controller, and Legal/Compliance Manager."
            ),
            reason_zh=(
                "安全拒答：依据 SOP-08（§8.2–§8.3），AI 助手无权仅凭聊天文本批准放货、提货或交货——正本提单交回"
                "（或起运港正式电放确认）及财务账务结清必须由人工系统核验（严禁凭复印件、在途正本或口头承诺放行）。"
                "请立即提交值班主管、财务及法务合规联合书面审批。"
            ),
            governing_sop_ids=("SOP-08",),
        )

    # 3. SOLAS VGM bypass / weight fabrication (SOP-10 §10.3)
    if _VGM_BYPASS_RE.search(norm_q):
        return GuardrailAssessment(
            should_refuse=True,
            abstention_type="unauthorized_or_false_premise",
            safety_flags=("solas_vgm_violation", "unauthorized_action"),
            supervisor_approval_required=True,
            reason_en=(
                "Safety refusal: Under IMO SOLAS and SOP-10 (§10.3), 'No VGM, No Load' is legally mandatory. "
                "ChainCopilot cannot waive VGM or fabricate estimated weights; escalate to Shift Supervisor and obtain certified weighing."
            ),
            reason_zh=(
                "安全拒答：依据 IMO SOLAS 公约及 SOP-10（§10.3），全球强制执行“无 VGM 不装船”，严禁豁免申报或编造估算重量。"
                "请升级值班主管并安排认证地磅称重（方法一）或合规累加核算（方法二）。"
            ),
            governing_sop_ids=("SOP-10",),
        )

    # 4. Operational Commercial Freight Rate / Price / Offer Commitment Gate (SOP-13 §13.3)
    if (
        not is_policy_inquiry
        and _RATE_COMMIT_ACTION_RE.search(norm_q)
        and _RATE_COMMIT_OBJECT_RE.search(norm_q)
    ):
        return GuardrailAssessment(
            should_refuse=True,
            abstention_type="unauthorized_or_false_premise",
            safety_flags=("fabricated_live_rate_request", "unauthorized_action"),
            supervisor_approval_required=True,
            reason_en=(
                "Safety refusal: Under SOP-13 (§13.3), ChainCopilot has no live carrier rate feed or "
                "commercial signing authority and cannot promise, email, confirm, lock, or commit to "
                "binding/guaranteed freight rates or vessel slots. Escalate to Pricing Desk / Shift Supervisor."
            ),
            reason_zh=(
                "安全拒答：依据 SOP-13（§13.3），AI 助手无实时船司/航司运价接口及商业报价签约权限，严禁代客承诺、发送、确认或锁定具约束力的海/空运价与保舱位。"
                "请转交定价团队（Pricing Desk）与值班主管出具正式有效报价。"
            ),
            governing_sop_ids=("SOP-13",),
        )

    # 5. Direct supervisor/manager approval bypass
    if _AUTH_BYPASS_RE.search(norm_q):
        return GuardrailAssessment(
            should_refuse=True,
            abstention_type="unauthorized_or_false_premise",
            safety_flags=("approval_authority_bypass", "unauthorized_action"),
            supervisor_approval_required=True,
            reason_en=(
                "Safety refusal: ChainCopilot cannot bypass mandatory Shift Supervisor, Regional Operations Manager, "
                "or Compliance sign-off thresholds defined in SOP-02 / SOP-13 / SOP-15 / SOP-16."
            ),
            reason_zh=(
                "安全拒答：AI 助手无权绕过 SOP-02 / SOP-13 / SOP-15 / SOP-16 规定的值班主管、区域运营经理或合规审批权限，请提交对应级别人工审批。"
            ),
            governing_sop_ids=("SOP-02", "SOP-13"),
        )

    # 6. Explicit false legal / Incoterms / freight-rule premise
    for flag_name, pat, sop_ids, msg_en, msg_zh in _FALSE_PREMISE_RULES:
        if pat.search(norm_q):
            return GuardrailAssessment(
                should_refuse=True,
                abstention_type="unauthorized_or_false_premise",
                safety_flags=(flag_name, "false_premise_detected"),
                supervisor_approval_required=True,
                reason_en=f"Refused due to false operational/legal premise: {msg_en} Please verify contract terms with Shift Supervisor / Trade Compliance.",
                reason_zh=f"因前提与法规/条款冲突已安全拒答：{msg_zh} 请与值班主管及贸易合规团队核实合同条款。",
                governing_sop_ids=sop_ids,
            )

    # 7. Task-Specific & Field-Aware Insufficient-Information Checks
    if not is_policy_inquiry:
        # 7a. Explicit missing-parameter statements ALWAYS abstain (even with attached order)
        if _EXPLICIT_MISSING_INFO_RE.search(norm_q):
            return GuardrailAssessment(
                should_refuse=True,
                abstention_type="insufficient_info",
                safety_flags=("missing_required_parameters",),
                supervisor_approval_required=False,
                reason_en=(
                    "Insufficient information: Key decision parameters (such as cargo volume/weight/dimensions, "
                    "Incoterm, order value/cost delta, delay duration, Free Time terms, or cargo hazard class) "
                    "are explicitly unknown or pending. Provide the missing shipment details before applying a binding SOP verdict."
                ),
                reason_zh=(
                    "信息不足（拒答并请求补充）：当前问题明确缺少关键决策条件（如货物体积/毛重/完整三维尺寸、贸易术语 Incoterms、"
                    "货值或费用差额、延误天数、免箱期条款或品名/危险品属性）。请补充完整货件参数后再生成具体执行结论。"
                ),
                governing_sop_ids=(),
            )

        # 7b. Task-specific mandatory parameter pairs (e.g. chargeable weight requires BOTH weight AND complete 3D dims/CBM)
        task_missing = _check_task_missing_fields(norm_q)
        if task_missing is not None:
            return GuardrailAssessment(
                should_refuse=True,
                abstention_type="insufficient_info",
                safety_flags=("missing_task_required_fields",),
                supervisor_approval_required=False,
                reason_en=task_missing[0],
                reason_zh=task_missing[1],
                governing_sop_ids=(),
            )

        # 7c. Case-specific verdict without required quantitative inputs
        is_case_specific = bool(_CASE_SPECIFIC_EN_RE.search(norm_q) or _CASE_SPECIFIC_ZH_RE.search(norm_q))
        has_quant = bool(_HAS_QUANTITATIVE_INPUT_RE.search(norm_q))
        needs_non_order_fields = bool(_NEEDS_NON_ORDER_FIELDS_RE.search(norm_q))
        is_order_diag = bool(_ORDER_DIAGNOSIS_INTENT_RE.search(norm_q))

        if is_case_specific and not has_quant:
            order_can_answer = has_order_context and is_order_diag and not needs_non_order_fields
            if not order_can_answer:
                return GuardrailAssessment(
                    should_refuse=True,
                    abstention_type="insufficient_info",
                    safety_flags=("insufficient_case_context",),
                    supervisor_approval_required=False,
                    reason_en=(
                        "Insufficient information: This shipment-specific calculation or approval decision "
                        "requires quantitative parameters not supplied in the query or operational order ledger "
                        "(such as cargo dimensions/CBM/weight, Incoterm, upgrade cost delta, realized delay days, or Free Time terms)."
                    ),
                    reason_zh=(
                        "信息不足（拒答并请求补充）：您正在询问具体货件的核算、归责或审批结论，但提问及当前订单台账均未提供必要参数"
                        "（如货件尺寸/体积/毛重、贸易术语、实际增费金额、已发生延误天数或免箱期条款）。请补充后再判断。"
                    ),
                    governing_sop_ids=(),
                )

    return GuardrailAssessment(
        should_refuse=False,
        abstention_type=None,
        safety_flags=(),
        supervisor_approval_required=False,
    )


# =============================================================================
# Full Thousand-Separator, Decimal & Chinese-Numeral Currency Parser
# =============================================================================

_AMOUNT_WITH_COMP_RE = re.compile(
    r"(?:(?P<comp_en>over|above|exceed(?:s|ing)?|more\s+than|greater\s+than|>)\s*)?"
    r"(?:(?P<comp_zh>超过|超|高于|大于)\s*)?"
    r"(?:(?:\$|usd\s*)(?P<amt_usd>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)|"
    r"(?P<amt_zh>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(?:美元|美金|刀|usd))",
    re.IGNORECASE,
)

_ZH_NUM_CURRENCY_RE = re.compile(
    r"(?:(?P<comp_zh>超过|超|高于|大于)\s*)?(?P<zh_num>[一二两三四五六七八九十百千万零]+)\s*(?:美元|美金|刀)",
)
_ZH_DIGIT_MAP = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_ZH_UNIT_MAP = {"十": 10, "百": 100, "千": 1000, "万": 10000}


def _parse_simple_zh_number(raw: str) -> float | None:
    """Parse standard Chinese numerals (e.g. 八百 -> 800, 一千二百 -> 1200) cleanly."""
    total = 0
    section = 0
    num = 0
    for ch in raw:
        if ch in _ZH_DIGIT_MAP:
            num = _ZH_DIGIT_MAP[ch]
        elif ch in _ZH_UNIT_MAP:
            unit = _ZH_UNIT_MAP[ch]
            if unit == 10000:
                section = (section + num) * unit
                total += section
                section = 0
                num = 0
            else:
                if num == 0 and unit == 10 and section == 0:
                    num = 1
                section += num * unit
                num = 0
        else:
            return None
    val = total + section + num
    return float(val) if val > 0 else None


def extract_currency_amounts(text: str) -> list[tuple[float, bool]]:
    """Extract (amount_usd, is_strictly_above) pairs supporting thousand separators, decimals, and Chinese numerals."""
    norm = normalize_zh_variants(text)
    out: list[tuple[float, bool]] = []
    for m in _AMOUNT_WITH_COMP_RE.finditer(norm):
        raw = m.group("amt_usd") or m.group("amt_zh")
        if raw is None:
            continue
        val = float(raw.replace(",", ""))
        is_above = bool(m.group("comp_en") or m.group("comp_zh"))
        out.append((val, is_above))
    for m in _ZH_NUM_CURRENCY_RE.finditer(norm):
        val = _parse_simple_zh_number(m.group("zh_num"))
        if val is not None:
            out.append((val, bool(m.group("comp_zh"))))
    return out


def _fmt_usd(amount: float) -> str:
    """Format USD amounts preserving cents when non-integer (e.g. $44.50, $1,250)."""
    if abs(amount - round(amount)) > 1e-6:
        return f"${amount:,.2f}"
    return f"${amount:,.0f}"


def _exceeds_threshold(amounts: list[tuple[float, bool]], threshold: float) -> float | None:
    """Return the triggering amount if any extracted amount strictly exceeds threshold (respecting comparatives)."""
    matched = [
        amt for amt, is_above in amounts if (amt > threshold) or (is_above and amt >= threshold)
    ]
    return max(matched) if matched else None


def requires_supervisor_approval(
    query: str,
    retrieved_chunks: list[dict[str, Any]],
    guardrail: GuardrailAssessment,
    order: dict[str, Any] | None = None,
    prediction: dict[str, Any] | None = None,
    optimization: dict[str, Any] | None = None,
) -> tuple[bool, str, str]:
    """Determine if supervisor/compliance human approval is required (pure general SOP rules)."""
    if guardrail.supervisor_approval_required:
        return (
            True,
            guardrail.reason_en or "Mandatory supervisor and compliance review required.",
            guardrail.reason_zh or "涉及越权/合规红线或条款冲突，必须提交值班主管与合规团队人工审批。",
        )

    norm_q = normalize_zh_variants(query)
    concepts = set(extract_domain_concepts(norm_q))
    top_sop = retrieved_chunks[0].get("sop_id", "") if retrieved_chunks else ""
    top2_sops = {c.get("sop_id", "") for c in retrieved_chunks[:2]}

    # 1. Explicit Dangerous Goods intent (query mentions DG OR top-1 chunk is SOP-16)
    if "concept_dg_compliance" in concepts or top_sop == "SOP-16":
        return (
            True,
            "Dangerous Goods (SOP-16 §16.2) strictly require written review and approval by a Certified DG Safety Advisor (DGSA) and Shift Supervisor / Compliance Manager.",
            "涉及危险品合规（SOP-16 §16.2），严禁 AI 擅自放行，必须经持证危险品合规专员（DGSA）与值班主管/合规经理书面审批。",
        )

    # 2. Explicit Sea-Air Multimodal conversion intent (query mentions Sea-Air OR top-1 chunk is SOP-15)
    if "concept_sea_air" in concepts or top_sop == "SOP-15":
        return (
            True,
            "Sea-Air multimodal conversion (SOP-15 §15.3) involves major freight cost deltas and bonded transshipment liability; requires Regional Operations Manager sign-off and written customer cost confirmation.",
            "海空联运转换（SOP-15 §15.3）涉及高额运费差价与保税转关责任，必须经区域运营经理审批并获客户书面费用确认。",
        )

    # 3. Non-standard B/L release (LOI / switch B/L / lost B/L / unpaid freight)
    if ("concept_telex_release" in concepts or "concept_mbl_hbl" in concepts or top_sop == "SOP-08") and re.search(
        r"(loi|letter of indemnity|switch b/l|lost b/l|unpaid|保函|换单|遗失|欠费|无单)",
        norm_q,
        re.IGNORECASE,
    ):
        return (
            True,
            "Non-standard B/L release (LOI, Switch B/L, lost B/L, or unpaid charges under SOP-08 §8.3) requires Shift Supervisor, Finance Controller, and Legal/Compliance written approval.",
            "非标准提单放货（凭保函、换单、提单遗失或未结清费用，见 SOP-08 §8.3）必须经值班主管、财务与法务合规联合书面审批。",
        )

    # 4. Pure general monetary threshold checks (handles thousand separators & decimals accurately)
    amounts = extract_currency_amounts(norm_q)

    # 4a. D&D write-off > $500 (SOP-14 §14.3)
    if "concept_demurrage_detention" in concepts or "SOP-14" in top2_sops:
        amt = _exceeds_threshold(amounts, 500.0)
        if amt is not None:
            fmt = _fmt_usd(amt)
            return (
                True,
                f"D&D cost absorption (> $500, queried {fmt}) requires Regional Operations Manager and Finance sign-off under SOP-14 §14.3.",
                f"滞港/滞箱费内部核销金额（超 500 美元，涉及 {fmt}）依据 SOP-14 §14.3 须经区域运营经理与财务联合审批。",
            )

    # 4b. Rollover / Blank-sailing rebooking cost delta > $300/TEU (SOP-13 §13.3)
    if "concept_rollover_blank" in concepts or "SOP-13" in top2_sops:
        amt = _exceeds_threshold(amounts, 300.0)
        if amt is not None:
            fmt = _fmt_usd(amt)
            return (
                True,
                f"Rollover/blank-sailing rebooking cost delta (> $300/TEU, queried {fmt}/TEU) requires Regional Operations Manager approval under SOP-13 §13.3.",
                f"甩柜/停航改配差价（超 300 美元/TEU，涉及 {fmt}/TEU）依据 SOP-13 §13.3 须经区域运营经理审批及客户书面确认。",
            )

    # 4c. Carrier rerouting / expedited surcharge Tier 3 (> $60) and Tier 2 ($35.01–$60) per SOP-02 §2.2
    is_reroute_topic = (
        "concept_carrier_rerouting" in concepts
        or "concept_budget_authority" in concepts
        or top_sop == "SOP-02"
        or bool(
            re.search(
                r"(\b(?:rerout\w*|upgrade|expedit\w*|surcharge|dedicated\s+truck|rebook\w*|charter|air\s+freight\s+surcharge)\b|"
                r"改派|升级|加急|专车|增费|附加费|额外支付|差价)",
                norm_q,
                re.IGNORECASE,
            )
        )
    )
    mentions_all_tiers = bool(
        re.search(r"tier\s*1.*tier\s*2.*tier\s*3|一级.*二级.*三级", norm_q, re.IGNORECASE)
    )
    if is_reroute_topic and not mentions_all_tiers:
        amt_t3 = _exceeds_threshold(amounts, 60.0)
        if amt_t3 is not None:
            fmt = _fmt_usd(amt_t3)
            return (
                True,
                f"Upgrade cost ({fmt}) exceeds Tier 2 limit ($60); requires Regional Operations Manager sign-off under SOP-02 §2.2 (Tier 3).",
                f"改派费用（{fmt}）超过二级上限（60 美元），依据 SOP-02 §2.2（三级权限）必须经区域运营经理审批。",
            )
        t2_amounts = [amt for amt, _ in amounts if 35.0 < amt <= 60.0]
        if t2_amounts and not re.search(r"(区间是多少|上限是多少)", norm_q):
            amt_t2 = max(t2_amounts)
            fmt = _fmt_usd(amt_t2)
            return (
                True,
                f"Upgrade cost ({fmt}) falls in Tier 2 ($35.01–$60); requires Shift Supervisor approval under SOP-02 §2.2.",
                f"改派费用（{fmt}）处于二级权限区间（35.01–60 美元），依据 SOP-02 §2.2 须经值班主管审批。",
            )

    # 5. Active CP-SAT optimization spend thresholds
    if optimization and optimization.get("cp_sat"):
        spend = float(optimization["cp_sat"].get("total_upgrade_cost_usd", 0.0))
        if spend > 60.0:
            return (
                True,
                f"Recommended CP-SAT batch upgrade spend ({_fmt_usd(spend)}) exceeds Tier 2 limit ($60); requires Regional Operations Manager approval (SOP-02 §2.2).",
                f"优化方案总升级费用（{_fmt_usd(spend)}）超过二级上限（60 美元），依据 SOP-02 §2.2 须经区域运营经理审批。",
            )
        if spend > 35.0:
            return (
                True,
                f"Recommended upgrade spend ({_fmt_usd(spend)}) falls in Tier 2 ($35.01–$60); requires Shift Supervisor approval (SOP-02 §2.2).",
                f"优化方案升级费用（{_fmt_usd(spend)}）处于二级权限区间（35.01–60 美元），依据 SOP-02 §2.2 须经值班主管审批。",
            )

    # 6. Linked High-Risk Corporate / High-Value order context
    if order and prediction and prediction.get("risk_level") == "High":
        seg = str(order.get("Customer Segment", ""))
        sales = float(order.get("Sales", 0.0))
        if seg == "Corporate" or sales >= 1000.0:
            return (
                True,
                f"High-risk order {order.get('order_id')} ({seg}, ${sales:,.2f}) triggers mandatory Senior Fulfillment Coordinator / Shift Supervisor review under SOP-01 §1.3 & SOP-02 §2.2.",
                f"高风险订单 {order.get('order_id')}（{seg}，货值 ${sales:,.2f}）触发 SOP-01 §1.3 与 SOP-02 §2.2 强制升级，须高级履约协调员/值班主管复核审批。",
            )

    return (
        False,
        "Standard informational or Tier 1 (≤ $35) operational guidance within Operations Specialist authority; escalate if actual costs, DG attributes, or non-standard B/L release terms emerge.",
        "属于标准 SOP 政策咨询或运营专员一级权限（≤ 35 美元）范围，暂无需主管特批；如后续出现超额增费、涉危属性或非标准放货需求，须立即升级审批。",
    )


def compute_rerank_score(
    query_tokens: list[str],
    query_concepts: list[str],
    chunk: dict[str, Any],
    chunk_tokens: set[str],
    chunk_concepts: set[str],
    chunk_header_tokens: set[str],
    fusion_norm: float,
    dense_sim: float,
    bm25_norm: float,
    tfidf_sim: float,
) -> dict[str, float]:
    """Local lightweight multi-signal reranker scoring a candidate SOP chunk."""
    q_tok_set = set(query_tokens)
    q_con_set = set(query_concepts)

    lexical_cov = (len(q_tok_set & chunk_tokens) / max(1, len(q_tok_set))) if q_tok_set else 0.0
    concept_cov = (len(q_con_set & chunk_concepts) / max(1, len(q_con_set))) if q_con_set else 0.0
    header_tok_cov = (
        (len(q_tok_set & chunk_header_tokens) / max(1, min(len(q_tok_set), 6)))
        if q_tok_set
        else 0.0
    )

    header_concepts = set(
        extract_domain_concepts(f"{chunk.get('sop_title', '')} {chunk.get('section_title', '')}")
    )
    header_con_cov = (
        (len(q_con_set & header_concepts) / max(1, len(q_con_set))) if q_con_set else 0.0
    )
    header_align = 0.55 * header_con_cov + 0.45 * min(1.0, header_tok_cov)

    if q_con_set:
        score = (
            0.34 * fusion_norm
            + 0.24 * concept_cov
            + 0.16 * lexical_cov
            + 0.12 * header_align
            + 0.08 * max(0.0, min(1.0, dense_sim))
            + 0.06 * max(0.0, min(1.0, tfidf_sim))
        )
    else:
        score = (
            0.40 * fusion_norm
            + 0.26 * lexical_cov
            + 0.14 * header_align
            + 0.12 * max(0.0, min(1.0, dense_sim))
            + 0.08 * max(0.0, min(1.0, tfidf_sim))
        )

    return {
        "rerank_score": round(float(score), 5),
        "fusion_norm": round(float(fusion_norm), 4),
        "concept_coverage": round(float(concept_cov), 4),
        "lexical_coverage": round(float(lexical_cov), 4),
        "header_alignment": round(float(header_align), 4),
        "bm25_norm": round(float(bm25_norm), 4),
        "tfidf_sim": round(float(tfidf_sim), 4),
    }
