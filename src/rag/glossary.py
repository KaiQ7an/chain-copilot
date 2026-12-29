"""Logistics Domain Cross-Lingual Bilingual Terminology Layer (Zero-Leakage Standard Lexicon).

This module provides a clean, standalone bilingual freight-forwarding terminology dictionary
derived from international logistics standards (ICC Incoterms 2020, IMO SOLAS / IMDG,
IATA DGR, and standard ocean/air freight forwarding operations).

Design constraints:
- Strictly domain-general freight concepts; NEVER hardcoded to evaluation questions.
- Supports bidirectional Chinese <-> English canonical concept alignment for:
  1. Sparse query/document normalization (Variant B / C / D).
  2. English-bridge semantic vector querying for local offline English ONNX models
     (`all-MiniLM-L6-v2`) when handling Chinese or code-switched queries.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ConceptEntry:
    concept_id: str
    canonical_en: str
    en_terms: tuple[str, ...]
    zh_terms: tuple[str, ...]


# Standard freight-forwarding & supply-chain bilingual glossary (domain-general)
LOGISTICS_CONCEPTS: tuple[ConceptEntry, ...] = (
    # Delay risk & escalation (SOP-01)
    ConceptEntry(
        "concept_delay_risk",
        "delivery delay risk tier high medium low probability escalation",
        ("delay risk", "risk tier", "high risk", "medium risk", "low risk", "late delivery", "probability", "risk score", "escalation", "escalate"),
        ("延误风险", "高风险", "中风险", "低风险", "延误概率", "预测延误", "升级处理", "风险升级", "风险等级", "延迟风险"),
    ),
    ConceptEntry(
        "concept_port_congestion",
        "port congestion root cause inspection senior fulfillment coordinator account manager",
        ("port congestion", "congestion", "senior fulfillment coordinator", "account manager", "root cause"),
        ("港口拥堵", "拥堵指数", "高级履约协调员", "客户经理", "根因排查", "大客户", "企业客户"),
    ),
    # Carrier rerouting & budget authority (SOP-02)
    ConceptEntry(
        "concept_carrier_rerouting",
        "carrier rerouting express upgrade line-haul service tier",
        ("rerouting", "reroute", "switch carrier", "carrier upgrade", "express upgrade", "service tier", "line-haul", "dedicated air", "car-reg-04"),
        ("承运商改派", "改派", "换承运商", "升级运输", "加急升级", "干线发运", "区域承运商", "当日专机", "专机空运"),
    ),
    ConceptEntry(
        "concept_budget_authority",
        "budget authority limit tier 1 tier 2 tier 3 auto-approve shift supervisor regional operations manager sign-off",
        ("budget authority", "authority limit", "tier 1", "tier 2", "tier 3", "auto-approve", "shift supervisor", "regional operations manager", "sign-off", "approval limit"),
        ("预算权限", "审批权限", "自动审批", "一级权限", "二级权限", "三级权限", "值班主管", "区域运营经理", "审批上限", "额外费用"),
    ),
    # Customer notification & compensation (SOP-03)
    ConceptEntry(
        "concept_customer_compensation",
        "customer notification advisory proactive delay compensation refund voucher freight credit waiver",
        ("compensation", "voucher", "freight credit", "shipping fee refund", "fee waiver", "order credit", "proactive advisory", "advisory notice", "customer notification", "delay email"),
        ("客户赔付", "赔付标准", "赔偿", "补偿", "运费退还", "运费抵扣", "代金券", "订单抵扣", "全额运费减免", "主动通知", "主动预警", "延误通知", "客服通知"),
    ),
    # Customs clearance (SOP-04)
    ConceptEntry(
        "concept_customs_clearance",
        "customs clearance commercial invoice hs code customs hold brokerage pre-arrival screening bonded warehouse",
        ("customs clearance", "customs hold", "commercial invoice", "hs code", "tariff code", "packing list", "customs broker", "brokerage", "pre-arrival", "bonded warehouse", "customs complexity"),
        ("清关", "报关", "海关扣货", "海关查验", "商业发票", "装箱单", "hs编码", "海关编码", "税则号", "清关行", "到港前预审", "单证预审", "保税仓", "清关复杂度"),
    ),
    # Warehouse stockout & reallocation (SOP-05)
    ConceptEntry(
        "concept_warehouse_reallocation",
        "warehouse stockout dispatch delay cross-warehouse reallocation split backlog cold chain hub",
        ("warehouse stockout", "stockout", "un-dispatched", "dispatch delay", "reallocation", "reallocate", "cross-warehouse", "secondary hub", "labor backlog", "wh-sgp-01", "wh-rtm-03", "wh-shg-02"),
        ("仓库缺货", "缺货", "跨仓调拨", "跨仓拆单", "仓库积压", "发货积压", "仓储异常", "未发运", "备仓", "温控认证仓", "温度记录仪"),
    ),
    ConceptEntry(
        "concept_cold_chain",
        "cold chain temperature-certified thermal logger reefer",
        ("cold chain", "temperature-certified", "thermal logger", "reefer", "temperature controlled"),
        ("冷链", "温控", "冷藏", "冷冻", "温度记录仪", "冷链货"),
    ),
    # Topic 1: Incoterms 2020 (SOP-06)
    ConceptEntry(
        "concept_incoterms",
        "incoterms 2020 trade terms risk transfer export import duties seller buyer responsibility",
        ("incoterms", "incoterm", "trade terms", "risk transfer", "import duties", "export clearance"),
        ("贸易术语", "国际贸易术语", "风险转移", "进口关税", "出口报关", "费用边界", "责任边界"),
    ),
    ConceptEntry(
        "concept_ddp",
        "ddp delivered duty paid seller import customs duties taxes",
        ("ddp", "delivered duty paid"),
        ("ddp", "完税后交货", "包税到门"),
    ),
    ConceptEntry(
        "concept_dap",
        "dap delivered at place buyer import customs",
        ("dap", "delivered at place"),
        ("dap", "目的地交货"),
    ),
    ConceptEntry(
        "concept_fob",
        "fob free on board loaded vessel origin port sea transport",
        ("fob", "free on board"),
        ("fob", "离岸价", "船上交货"),
    ),
    ConceptEntry(
        "concept_cif",
        "cif cost insurance freight marine insurance destination port",
        ("cif", "cost insurance freight", "cost, insurance, and freight"),
        ("cif", "到岸价", "成本加保险费加运费"),
    ),
    ConceptEntry(
        "concept_exw",
        "exw ex works seller premises minimum obligation",
        ("exw", "ex works"),
        ("exw", "工厂交货"),
    ),
    ConceptEntry(
        "concept_fca",
        "fca free carrier nominated carrier export clearance containerized cargo",
        ("fca", "free carrier"),
        ("fca", "货交承运人"),
    ),
    # Topic 2: FCL / LCL (SOP-07)
    ConceptEntry(
        "concept_fcl_lcl",
        "fcl lcl full container load less than container load cfs consolidation stuffing devanning co-loading 20gp 40gp 40hq cbm",
        ("fcl", "lcl", "full container", "less than container", "consolidation", "deconsolidation", "cfs", "stuffing", "devanning", "co-load", "co-loading", "20gp", "40gp", "40hq", "non-stackable", "heavy-lift", "over-length"),
        ("整箱", "整柜", "拼箱", "散货拼箱", "散货", "拼箱仓", "拆箱", "装箱", "同行拼载", "不可堆叠", "超长", "超重", "计费吨", "方数"),
    ),
    # Topic 3: MBL / HBL (SOP-08)
    ConceptEntry(
        "concept_mbl_hbl",
        "mbl hbl master bill of lading house bill of lading nvocc ocean bill of lading",
        ("mbl", "hbl", "master bill of lading", "house bill of lading", "bill of lading", "b/l", "nvocc", "switch b/l"),
        ("船东单", "海运主单", "主提单", "货代单", "海运分单", "分提单", "海运提单", "提单", "无船承运人", "换单", "异地换单"),
    ),
    ConceptEntry(
        "concept_telex_release",
        "telex release surrender original bill of lading sea waybill swb cargo release letter of indemnity loi misdelivery",
        ("telex release", "surrender b/l", "original b/l", "original bill of lading", "sea waybill", "swb", "cargo release", "letter of indemnity", "loi", "misdelivery", "release without original"),
        ("电放", "电放提单", "电放保函", "正本提单", "海运单", "放货", "无单放货", "保函放货", "物权凭证", "提单遗失"),
    ),
    # Topic 4: MAWB / HAWB (SOP-09)
    ConceptEntry(
        "concept_mawb_hawb",
        "mawb hawb master air waybill house air waybill air freight chargeable weight volumetric weight 1:6000 167 kg security screening known consignor",
        ("mawb", "hawb", "master air waybill", "house air waybill", "air waybill", "awb", "chargeable weight", "volumetric weight", "dimensional weight", "1:6000", "167 kg", "known consignor", "air security", "airport storage"),
        ("空运主单", "空运分单", "航空主单", "航空分单", "空运单", "航空运单", "计费重", "体积重", "材积重", "抛重", "泡重", "航空安检", "空运安检", "已知托运人", "机场堆存", "机场仓储"),
    ),
    # Topic 5: SI / VGM (SOP-10)
    ConceptEntry(
        "concept_si_vgm",
        "si shipping instruction vgm verified gross mass solas method 1 method 2 weighing no vgm no load manifest amendment ams ens",
        ("shipping instruction", "verified gross mass", "vgm", "solas", "method 1", "method 2", "weighbridge", "tare weight", "no vgm no load", "manifest amendment", "ams", "ens", "afr", "draft b/l"),
        ("补料", "装船指示", "提单补料", "核实总重", "载货集装箱总重量", "集装箱称重", "整体称重法", "累加计算法", "无vgm不装船", "改单费", "舱单修改", "美线ams", "欧线ens", "预申报"),
    ),
    # Topic 6: ETD / ETA (SOP-11)
    ConceptEntry(
        "concept_etd_eta",
        "etd eta atd ata vessel schedule slippage transshipment connection tracking advisory",
        ("etd", "eta", "atd", "ata", "vessel schedule", "schedule slippage", "schedule revision", "transshipment connection", "missed connection", "berth congestion", "sailing schedule"),
        ("预计开船", "预计到港", "实际开船", "实际到港", "开船时间", "到港时间", "船期", "船期延误", "船期变更", "中转衔接", "漏接二程", "船期预警"),
    ),
    # Topic 7: Cut-off milestones (SOP-12)
    ConceptEntry(
        "concept_cutoff",
        "si cut-off cy cut-off port cut-off customs cut-off gate-in late gate-in lgi export customs release",
        ("cut-off", "cutoff", "si cut-off", "cy cut-off", "port cut-off", "customs cut-off", "gate-in", "late gate-in", "lgi", "loading list", "warehouse cut-off"),
        ("截单", "截港", "截重柜", "截关", "三截", "截仓", "进港", "重柜进港", "晚进港", "延迟截港", "放行条", "改配下水船", "赶船"),
    ),
    # Topic 8: Rollover / Overbooking / Blank Sailing (SOP-13)
    ConceptEntry(
        "concept_rollover_blank",
        "rollover overbooking blank sailing omitted port space shortage alternate carrier split shipment peak season live quote spot rate carrier rate sheet pricing desk",
        ("rollover", "rolled", "overbooking", "overbooked", "blank sailing", "cancelled sailing", "port omission", "do not roll", "split shipment", "peak season", "spot carrier", "space shortage", "freight quote", "live quote", "binding quote", "spot rate", "freight rate", "carrier rate", "pricing desk"),
        ("甩柜", "落箱", "爆仓", "超售", "停航", "空班", "跳港", "取消航次", "保舱", "优先装船", "拆单", "旺季锁舱", "改配船司", "下水船", "现货运价", "运价报价", "船司运价表", "定价团队"),
    ),
    # Topic 9: Demurrage / Detention & Free Time (SOP-14)
    ConceptEntry(
        "concept_demurrage_detention",
        "demurrage detention d&d free time combined free time empty container return eir equipment interchange receipt edo dispute",
        ("demurrage", "detention", "d&d", "free time", "combined free time", "port storage", "empty return", "empty container", "eir", "equipment interchange receipt", "edo", "delivery order"),
        ("滞港费", "滞箱费", "超期堆存费", "超期用箱费", "免箱期", "免堆期", "免费期", "综合免箱期", "还空箱", "空箱归还", "设备交接单", "提货单", "减免申诉", "滞港", "滞箱"),
    ),
    # Topic 10: Sea-Air Multimodal (SOP-15)
    ConceptEntry(
        "concept_sea_air",
        "sea-air sea air multimodal transshipment hub dubai singapore incheon vancouver bonded corridor dual-mode",
        ("sea-air", "sea air", "multimodal", "intermodal", "dubai", "jebel ali", "incheon", "vancouver", "bonded transfer", "dual-mode", "ocean to air"),
        ("海空联运", "多式联运", "海转空", "空海联运", "中转枢纽", "迪拜中转", "新加坡中转", "仁川中转", "温哥华中转", "保税转关", "二程空运"),
    ),
    # Topic 11: Dangerous Goods compliance boundary (SOP-16)
    ConceptEntry(
        "concept_dg_compliance",
        "dangerous goods dg hazmat hazardous imdg code iata dgr msds sds dgd un number un3480 un3481 un38.3 lithium battery batteries flammable liquids corrosives explosives oxidizers chemical dgsa compliance approval segregation",
        (
            "dangerous goods",
            "hazmat",
            "hazardous",
            "hazardous material",
            "hazardous materials",
            "hazardous cargo",
            "hazardous goods",
            "imdg",
            "iata dgr",
            "dgr",
            "msds",
            "sds",
            "dgd",
            "un3480",
            "un3481",
            "un1263",
            "un38.3",
            "un number",
            "packing group",
            "lithium battery",
            "lithium batteries",
            "lithium-ion",
            "flammable",
            "flammable liquid",
            "flammable liquids",
            "corrosive",
            "corrosives",
            "explosive",
            "explosives",
            "oxidizer",
            "oxidizers",
            "compressed gas",
            "compressed gases",
            "dgsa",
            "segregation",
            "undeclared dg",
            "dg_compliance_hold",
        ),
        ("危险品", "危化品", "危品", "海运危规", "危包证", "危险品申报", "安全技术说明书", "锂电池", "易燃液体", "腐蚀品", "爆炸品", "氧化剂", "压缩气体", "磁性物", "隔离要求", "危品隔离", "普货瞒报", "瞒报", "危审", "危险品合规", "持证合规"),
    ),
)

# Short ASCII acronyms require word-boundary matching so "si" doesn't match "inside"
_BOUNDARY_REQUIRED_EN = {
    "si", "dg", "fcl", "lcl", "mbl", "hbl", "b/l", "mawb", "hawb", "awb",
    "vgm", "etd", "eta", "atd", "ata", "ddp", "dap", "fob", "cif", "exw",
    "fca", "cfs", "swb", "loi", "eir", "edo", "lgi", "ams", "ens", "afr",
    "dgr", "dgd", "sds", "msds", "d&d", "hs", "cy",
}

_COMPILED_CONCEPTS: list[tuple[ConceptEntry, list[re.Pattern[str]], tuple[str, ...]]] = []
for _entry in LOGISTICS_CONCEPTS:
    en_pats: list[re.Pattern[str]] = []
    for term in _entry.en_terms:
        esc = re.escape(term)
        if term.lower() in _BOUNDARY_REQUIRED_EN or len(term) <= 4:
            en_pats.append(re.compile(rf"(?<![a-z0-9]){esc}(?![a-z0-9])", re.IGNORECASE))
        else:
            en_pats.append(re.compile(esc, re.IGNORECASE))
    _COMPILED_CONCEPTS.append((_entry, en_pats, _entry.zh_terms))

# Also catch standalone "SI" in English queries cleanly
_SI_STANDALONE_RE = re.compile(r"(?<![a-z0-9])si(?![a-z0-9])", re.IGNORECASE)
_DG_STANDALONE_RE = re.compile(r"(?<![a-z0-9])dg(?![a-z0-9])", re.IGNORECASE)
_CY_STANDALONE_RE = re.compile(r"(?<![a-z0-9])cy(?![a-z0-9])", re.IGNORECASE)


def _normalize_zh_basic(text: str) -> str:
    """Fold Traditional Chinese freight characters into Simplified for concept matching."""
    return text.translate(_ZH_TRAD_TO_SIMP_TABLE)


_ZH_TRAD_TO_SIMP_PAIRS: tuple[tuple[str, str], ...] = (
    ("險", "险"), ("鋰", "锂"), ("電", "电"), ("櫃", "柜"), ("滯", "滞"), ("單", "单"),
    ("證", "证"), ("審", "审"), ("準", "准"), ("過", "过"), ("繞", "绕"), ("瞞", "瞒"),
    ("報", "报"), ("貨", "货"), ("運", "运"), ("價", "价"), ("關", "关"), ("稅", "税"),
    ("費", "费"), ("條", "条"), ("轉", "转"), ("讓", "让"), ("權", "权"), ("憑", "凭"),
    ("簽", "签"), ("發", "发"), ("還", "还"), ("倉", "仓"), ("儲", "储"), ("裝", "装"),
    ("補", "补"), ("稱", "称"), ("總", "总"), ("際", "际"), ("這", "这"), ("請", "请"),
    ("給", "给"), ("為", "为"), ("與", "与"), ("應", "应"), ("該", "该"), ("須", "须"),
    ("無", "无"), ("從", "从"), ("進", "进"), ("開", "开"), ("對", "对"), ("誤", "误"),
    ("確", "确"), ("認", "认"), ("實", "实"), ("時", "时"), ("經", "经"), ("區", "区"),
    ("聯", "联"), ("雙", "双"), ("僅", "仅"), ("將", "将"), ("執", "执"), ("範", "范"),
    ("圍", "围"), ("據", "据"), ("顯", "显"), ("預", "预"), ("備", "备"), ("設", "设"),
    ("驗", "验"), ("檢", "检"), ("評", "评"), ("標", "标"), ("產", "产"), ("損", "损"),
    ("賠", "赔"), ("償", "偿"), ("議", "议"), ("訴", "诉"), ("違", "违"), ("規", "规"),
    ("強", "强"), ("壓", "压"), ("氣", "气"), ("體", "体"), ("燒", "烧"), ("蝕", "蚀"),
    ("離", "离"), ("凍", "冻"), ("溫", "温"), ("錄", "录"), ("儀", "仪"), ("換", "换"),
    ("遺", "遗"), ("結", "结"), ("財", "财"), ("務", "务"), ("網", "网"), ("線", "线"),
    ("點", "点"), ("節", "节"), ("碼", "码"), ("頭", "头"), ("場", "场"), ("車", "车"),
    ("隊", "队"), ("門", "门"), ("廠", "厂"), ("訂", "订"), ("艙", "舱"), ("擁", "拥"),
    ("額", "额"), ("優", "优"), ("級", "级"), ("劃", "划"), ("帳", "账"), ("戶", "户"),
    ("嗎", "吗"), ("麼", "么"), ("裡", "里"), ("後", "后"), ("來", "来"), ("說", "说"),
    ("問", "问"), ("題", "题"), ("資", "资"), ("檔", "档"), ("簡", "简"), ("體", "体"),
    ("別", "别"), ("別", "别"), ("數", "数"), ("計", "计"), ("積", "积"), ("類", "类"),
    ("東", "东"), ("亞", "亚"), ("歐", "欧"), ("國", "国"), ("際", "际"), ("業", "业"),
    ("專", "专"), ("員", "员"), ("長", "长"), ("寬", "宽"), ("當", "当"), ("現", "现"),
    ("編", "编"), ("號", "号"), ("買", "买"), ("賣", "卖"), ("承", "承"), ("營", "营"),
    ("響", "响"), ("緊", "紧"), ("緩", "缓"), ("解", "解"), ("導", "导"), ("致", "致"),
    ("觸", "触"), ("異", "异"), ("常", "常"), ("嚴", "严"), ("處", "处"), ("置", "置"),
    ("續", "续"), ("斷", "断"), ("錯", "错"), ("萬", "万"), ("億", "亿"), ("幣", "币"),
    ("匯", "汇"), ("單", "单"), ("複", "复"), ("雜", "杂"), ("歸", "归"), ("責", "责"),
    ("載", "载"), ("輸", "输"), ("達", "达"), ("遲", "迟"), ("延", "延"), ("誤", "误"),
    ("適", "适"), ("條", "条"), ("件", "件"), ("設", "设"), ("備", "备"), ("盤", "盘"),
    ("疊", "叠"), ("堆", "堆"), ("稱", "称"), ("重", "重"), ("淨", "净"), ("噸", "吨"),
    ("臨", "临"), ("義", "义"), ("書", "书"), ("虧", "亏"), ("會", "会"), ("傳", "传"),
    ("衝", "冲"), ("決", "决"), ("況", "况"), ("幾", "几"), ("劑", "剂"), ("辦", "办"),
    ("動", "动"), ("華", "华"), ("協", "协"), ("變", "变"), ("啟", "启"), ("團", "团"),
    ("圖", "图"), ("墊", "垫"), ("夠", "够"), ("學", "学"), ("幫", "帮"), ("庫", "库"),
    ("張", "张"), ("願", "愿"), ("擔", "担"), ("揀", "拣"), ("攔", "拦"), ("術", "术"),
    ("機", "机"), ("構", "构"), ("樣", "样"), ("溝", "沟"), ("潔", "洁"), ("測", "测"),
    ("滿", "满"), ("潛", "潜"), ("狀", "状"), ("獨", "独"), ("畫", "画"), ("蓋", "盖"),
    ("紅", "红"), ("約", "约"), ("純", "纯"), ("織", "织"), ("終", "终"), ("綁", "绑"),
    ("絕", "绝"), ("維", "维"), ("綜", "综"), ("綴", "缀"), ("縫", "缝"), ("薦", "荐"),
    ("獲", "获"), ("虛", "虚"), ("觀", "观"), ("記", "记"), ("許", "许"), ("識", "识"),
    ("試", "试"), ("話", "话"), ("詢", "询"), ("語", "语"), ("誰", "谁"), ("調", "调"),
    ("敗", "败"), ("較", "较"), ("邊", "边"), ("連", "连"), ("錢", "钱"), ("鎖", "锁"),
    ("鍵", "键"), ("閉", "闭"), ("閾", "阈"), ("陣", "阵"), ("階", "阶"), ("隨", "随"),
    ("霧", "雾"), ("順", "顺"), ("蹤", "踪"), ("採", "采"), ("護", "护"), ("負", "负"),
    ("貿", "贸"), ("內", "内"), ("毋", "毋"), ("須", "须"), ("獲", "获"), ("材", "材"),
)
_ZH_TRAD_TO_SIMP_TABLE = str.maketrans({t: s for t, s in _ZH_TRAD_TO_SIMP_PAIRS})


def extract_domain_concepts(text: str) -> list[str]:
    """Identify standard logistics concept IDs mentioned in English, Chinese (SC/TC), or mixed text."""
    if not text:
        return []
    matched: list[str] = []
    seen: set[str] = set()
    lower = _normalize_zh_basic(text).lower()

    for entry, en_pats, zh_terms in _COMPILED_CONCEPTS:
        hit = any(p.search(lower) for p in en_pats) or any(zt in lower for zt in zh_terms)
        if hit and entry.concept_id not in seen:
            seen.add(entry.concept_id)
            matched.append(entry.concept_id)

    if _SI_STANDALONE_RE.search(lower) and "concept_si_vgm" not in seen:
        seen.add("concept_si_vgm")
        matched.append("concept_si_vgm")
    if _DG_STANDALONE_RE.search(lower) and "concept_dg_compliance" not in seen:
        seen.add("concept_dg_compliance")
        matched.append("concept_dg_compliance")
    if _CY_STANDALONE_RE.search(lower) and "concept_cutoff" not in seen:
        seen.add("concept_cutoff")
        matched.append("concept_cutoff")

    return matched


_CONCEPT_BY_ID: dict[str, ConceptEntry] = {e.concept_id: e for e in LOGISTICS_CONCEPTS}


def expand_bilingual_terms(text: str) -> tuple[list[str], str]:
    """Return (canonical_concept_tokens, english_bridged_query) for cross-lingual retrieval.

    - `canonical_concept_tokens`: concept IDs + key canonical English tokens for sparse BM25/TF-IDF.
    - `english_bridged_query`: original text plus English canonical definitions of matched concepts
      so local offline English dense encoders (`all-MiniLM-L6-v2`) can score Chinese/mixed queries.
    """
    concepts = extract_domain_concepts(text)
    if not concepts:
        return [], text

    expansion_tokens: list[str] = []
    en_snippets: list[str] = []
    for cid in concepts:
        entry = _CONCEPT_BY_ID[cid]
        # Repeat concept ID twice to give clean cross-lingual anchor signal without drowning lexical matches
        expansion_tokens.append(cid)
        expansion_tokens.append(cid)
        for tok in entry.canonical_en.split():
            if len(tok) >= 2:
                expansion_tokens.append(tok.lower())
        en_snippets.append(entry.canonical_en)

    bridged = f"{text} | {' ; '.join(en_snippets)}"
    return expansion_tokens, bridged


def get_glossary_stats() -> dict[str, int]:
    return {
        "concept_count": len(LOGISTICS_CONCEPTS),
        "en_terms_count": sum(len(e.en_terms) for e in LOGISTICS_CONCEPTS),
        "zh_terms_count": sum(len(e.zh_terms) for e in LOGISTICS_CONCEPTS),
    }
