"""Carrier Capacity & Slot Radar + 10-Step Freight Workflow + 3 Demo Scenarios (V2.6).

De-branded, compliance-safe backend engine inspired by browser-based ocean slot
monitoring patterns (state-transition diffing, UN/LOCODE normalization, equipment
canonicalization, reference-anchored delta alerts, cooldown deduplication, quiet-hours
channel gating, progressive 429 backoff, and 30-day release-window trend aggregation).

Design principles:
- Strictly de-branded: zero carrier brand names, credentials, cookies, or live scraping URLs.
- Read-only monitoring contract: never submits or automates carrier bookings.
- Evidence-honest scenarios: cites V2.5/V2.6 isolated retrospective audit figures verbatim,
  including negative findings (negative demand-surge net margin, standby buffer failure on
  sailing-cancellation days, and zero extra gain from CVaR weights on the 95a77d0 plateau).
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

SlotStatus = Literal["SOLD_OUT", "LOW_STOCK", "AVAILABLE", "UNKNOWN_AVAILABLE", "CANCELLED"]
AlertSeverity = Literal["critical", "high", "medium", "info"]
TransitionType = Literal[
    "SLOT_RELEASED_SUFFICIENT",
    "PARTIAL_RELEASE_LOW_STOCK",
    "STOCK_REPLENISHED_SUFFICIENT",
    "ALLOCATION_DISCLOSED",
    "SLOT_DEPLETED",
    "STOCK_DROPPED_LOW",
    "ALLOCATION_DELTA_CHANGED",
    "SAILING_CANCELLED",
    "UNKNOWN_AVAILABILITY_OPENED",
]

# =============================================================================
# De-Branded Metadata & Provenance Constants
# =============================================================================

RADAR_SCHEMA_VERSION = "carrier-slot-radar-v1.0"
DATA_PROVENANCE_NOTICE = (
    "Synthetic carrier slot feed using the standardized Browser Extension / Carrier EDI "
    "read-only contract (zero live scraping credentials, zero cookies, zero auto-booking). "
    "Empirical stress benchmarks cite ChainCopilot V2.5 isolated retrospective DataCo audits."
)

# =============================================================================
# UN/LOCODE Port Registry & Equipment Canonicalizer
# =============================================================================

PORT_ALIASES: dict[str, tuple[str, ...]] = {
    "CNTXG": ("Tianjinxingang", "Xingang", "Tianjin Xingang", "天津新港", "新港"),
    "CNTSN": ("Tianjin", "天津"),
    "CNSHA": ("Shanghai", "上海"),
    "CNNGB": ("Ningbo", "宁波"),
    "CNYTN": ("Yantian", "盐田"),
    "CNSZX": ("Shenzhen", "Shekou", "深圳", "蛇口"),
    "CNTAO": ("Qingdao", "青岛"),
    "CNXMN": ("Xiamen", "厦门"),
    "CNDLC": ("Dalian", "大连"),
    "CNNSA": ("Nansha", "南沙"),
    "HKHKG": ("Hong Kong", "香港"),
    "SGSIN": ("Singapore", "新加坡"),
    "MYPKG": ("Port Klang", "巴生港"),
    "KRPUS": ("Busan", "釜山"),
    "NLRTM": ("Rotterdam", "鹿特丹"),
    "DEHAM": ("Hamburg", "汉堡"),
    "DEBRV": ("Bremerhaven", "不来梅哈芬"),
    "BEANR": ("Antwerp", "安特卫普"),
    "GBFXT": ("Felixstowe", "菲利克斯托"),
    "FRLEH": ("Le Havre", "勒阿弗尔"),
    "USLAX": ("Los Angeles", "洛杉矶"),
    "USLGB": ("Long Beach", "长滩"),
    "USHOU": ("Houston", "休斯顿"),
    "USNYC": ("New York", "纽约"),
    "AUMEL": ("Melbourne", "墨尔本"),
    "AUSYD": ("Sydney", "悉尼"),
}

_PORT_LOOKUP: dict[str, str] = {}
for _code, _aliases in PORT_ALIASES.items():
    for _alias in (_code, *_aliases):
        _key = _alias.lower()
        if _key not in _PORT_LOOKUP:
            _PORT_LOOKUP[_key] = _code

SUPPORTED_EQUIPMENT: tuple[str, ...] = ("20GP", "40GP", "40HQ", "45HQ", "ANY")
_PAREN_LOCODE_RE = re.compile(r"[（(]\s*([A-Z]{2}[A-Z0-9]{3})\s*[)）]")
_LEAD_LOCODE_RE = re.compile(r"^([A-Z]{2}[A-Z0-9]{3})(?:\s*[-—\s]|$)")
_SPLIT_DELIM_RE = re.compile(r"[,，(（]| +[-—] +")


def normalize_port(raw_port: str) -> str:
    """Resolve a city name, Chinese alias, or UN/LOCODE into a 5-char UN/LOCODE."""
    raw = str(raw_port or "").strip()
    if not raw:
        raise ValueError("Unknown port: empty value; provide a 5-character UN/LOCODE.")
    candidates = [
        raw,
        _SPLIT_DELIM_RE.split(raw)[0].strip(),
        raw.removesuffix("港"),
    ]
    for cand in candidates:
        if not cand:
            continue
        hit = _PORT_LOOKUP.get(cand.lower())
        if hit:
            return hit
    upper = raw.upper()
    paren_match = _PAREN_LOCODE_RE.search(upper)
    if paren_match:
        return paren_match.group(1)
    lead_match = _LEAD_LOCODE_RE.match(upper)
    if lead_match:
        return lead_match.group(1)
    raise ValueError(f"Unknown port '{raw}': provide a valid 5-character UN/LOCODE.")


def canonicalize_equipment(raw_equipment: str) -> str:
    """Normalize carrier container equipment descriptors (e.g., 40HC -> 40HQ)."""
    cleaned = re.sub(r"\([^)]*\)", "", str(raw_equipment or "").strip().upper())
    cleaned = re.sub(r"[\s'\"`\-_]+", "", cleaned)
    cleaned = re.sub(r"^(20|40|45)(?:FT|FEET)", r"\1", cleaned)
    if cleaned == "ANY":
        return "ANY"
    if re.fullmatch(r"20(GP|DRY|DRYSTANDARD|STANDARDDRY|STANDARD|ST|DC)", cleaned):
        return "20GP"
    if re.fullmatch(r"40(GP|DRY|DRYSTANDARD|STANDARDDRY|STANDARD|ST|DC)", cleaned):
        return "40GP"
    if re.fullmatch(
        r"40(HQ|HC|DRYHIGH|HIGH|HDRY|HIGHDRY|HIGHCUBE|DRYHIGHCUBE|HIGHCUBEDRY)",
        cleaned,
    ):
        return "40HQ"
    if re.fullmatch(
        r"45(HQ|HC|DRYHIGH|HIGH|HDRY|HIGHDRY|HIGHCUBE|DRYHIGHCUBE|HIGHCUBEDRY)",
        cleaned,
    ):
        return "45HQ"
    normalized = cleaned.replace("40HC", "40HQ").replace("45HC", "45HQ")
    if normalized not in ("20GP", "40GP", "40HQ", "45HQ"):
        raise ValueError(f"Unsupported container equipment type: '{raw_equipment}'.")
    return normalized


def parse_iso_date(raw_date: str) -> date:
    """Validate and parse strict YYYY-MM-DD ISO dates."""
    if not isinstance(raw_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
        raise ValueError(f"Invalid ISO date '{raw_date}': expected YYYY-MM-DD.")
    try:
        return date.fromisoformat(raw_date)
    except ValueError as exc:
        raise ValueError(f"Invalid calendar date '{raw_date}'.") from exc


def parse_rate_usd(rate_value: float | str | None) -> float | None:
    """Extract numeric USD freight rate while safely returning None for restricted quotes."""
    if rate_value is None or rate_value == "":
        return None
    if isinstance(rate_value, (int, float)):
        if not math.isfinite(float(rate_value)) or float(rate_value) < 0:
            raise ValueError(f"Invalid freight rate: {rate_value}")
        return round(float(rate_value), 2)
    text = str(rate_value).strip()
    if re.search(r"restricted", text, re.IGNORECASE):
        return None
    match = re.search(r"\b(\d+(?:\.\d+)?)\b", text.replace(",", ""))
    if not match:
        return None
    return round(float(match.group(1)), 2)


# =============================================================================
# Data Contracts for Carrier Capacity & Slot Radar
# =============================================================================


@dataclass(frozen=True)
class SlotSnapshot:
    """Standardized carrier sailing capacity snapshot (extension / EDI contract)."""

    carrier_code: str
    carrier_name: str
    service_loop: str
    vessel: str
    voyage: str
    origin: str
    destination: str
    etd: str
    eta: str
    equipment_type: str
    remaining_teu: int | None
    rate_usd: float | None
    availability_flag: bool = True
    sailing_status: str = "OPEN"
    transit_days: int = 34
    reliability_score: float = 0.85
    rate_type: Literal["CONTRACT", "SPOT", "RESTRICTED"] = "CONTRACT"
    captured_at: str = "2026-12-28T10:00:00+08:00"
    source_channel: str = "synthetic_extension_contract"

    def sailing_key(self) -> str:
        return f"{self.carrier_code}|{self.vessel}|{self.voyage}|{self.etd}|{self.equipment_type}"


@dataclass(frozen=True)
class MonitorTaskConfig:
    """Monitoring rule configuration for a lane and ETD window."""

    task_id: str
    name: str
    origin: str
    destination: str
    start_date: str
    end_date: str
    equipment_types: tuple[str, ...] = ("40HQ",)
    required_quantities: dict[str, int] = field(default_factory=lambda: {"40HQ": 4})
    delta_threshold: int = 2
    low_stock_threshold: int = 3
    max_rate_usd: float | None = None
    allow_unknown_available: bool = False
    cooldown_minutes: int = 30
    poll_interval_minutes: int = 5
    quiet_hours_enabled: bool = True
    quiet_start_hhmm: str = "22:00"
    quiet_end_hhmm: str = "08:00"
    muted: bool = False


@dataclass(frozen=True)
class SailingState:
    """Persisted per-sailing monitoring state (with reference anchor and cooldown)."""

    sailing_key: str
    status: SlotStatus
    remaining_teu: int | None
    reference_teu: int | None
    last_rate_usd: float | None = None
    last_alert_at: str | None = None
    last_alert_severity: AlertSeverity | None = None
    etd: str = ""


@dataclass(frozen=True)
class SlotAlertEvent:
    """Actionable state-transition alert produced by the radar engine."""

    alert_id: str
    sailing_key: str
    carrier_code: str
    carrier_name: str
    vessel: str
    voyage: str
    lane: str
    etd: str
    eta: str
    equipment_type: str
    previous_status: SlotStatus | Literal["NEW"]
    current_status: SlotStatus
    previous_teu: int | None
    current_teu: int | None
    required_teu: int
    rate_usd: float | None
    transition_type: TransitionType
    severity: AlertSeverity
    reason: str
    suppressed_by_cooldown: bool
    channels_routed: list[str]
    sound_silenced: bool
    recommended_next_step: str
    evaluated_at: str


@dataclass(frozen=True)
class AlternativeCarrierOption:
    """Ranked alternate carrier routing suggestion when primary capacity is constrained."""

    carrier_code: str
    carrier_name: str
    service_loop: str
    vessel: str
    voyage: str
    lane: str
    etd: str
    eta: str
    equipment_type: str
    remaining_teu: int | None
    rate_usd: float | None
    rate_type: str
    rate_delta_vs_benchmark_usd: float | None
    transit_days: int
    reliability_score: float
    composite_score: float
    coverage_ratio: float
    approval_tier: Literal["Auto", "Supervisor", "Operations Manager"]
    rationale: str


# =============================================================================
# Core Monitoring State Machine, Cooldown & Backoff Logic
# =============================================================================

BACKOFF_429_MINUTES: tuple[int, ...] = (3, 5, 7, 10)
MAX_CONSECUTIVE_429 = 5
GLOBAL_429_COOLDOWN_MINUTES = 2


def compute_backoff_policy(
    consecutive_429: int = 0,
    transient_failures: int = 0,
) -> dict[str, Any]:
    """Deterministic port of progressive 429 cooldown & exponential retry backoff."""
    if consecutive_429 < 0 or transient_failures < 0:
        raise ValueError("Failure counters must be non-negative.")

    if consecutive_429 >= MAX_CONSECUTIVE_429:
        return {
            "action": "PAUSE_TASK",
            "reason": (
                f"Reached {consecutive_429}/{MAX_CONSECUTIVE_429} consecutive HTTP 429 rate limits; "
                "pause monitoring and raise poll interval to 6-10 minutes before resuming."
            ),
            "task_cooldown_seconds": 0,
            "global_cooldown_seconds": GLOBAL_429_COOLDOWN_MINUTES * 60,
            "requires_human_resume": True,
        }
    if consecutive_429 > 0:
        idx = min(len(BACKOFF_429_MINUTES) - 1, consecutive_429 - 1)
        mins = BACKOFF_429_MINUTES[idx]
        return {
            "action": "BACKOFF_429",
            "reason": (
                f"HTTP 429 rate limit ({consecutive_429}/{MAX_CONSECUTIVE_429}); "
                f"global cooldown {GLOBAL_429_COOLDOWN_MINUTES}m, lane retry after {mins}m."
            ),
            "task_cooldown_seconds": mins * 60,
            "global_cooldown_seconds": GLOBAL_429_COOLDOWN_MINUTES * 60,
            "requires_human_resume": False,
        }
    if transient_failures >= 5:
        return {
            "action": "PAUSE_TASK",
            "reason": "5 consecutive transient transport failures; pause for operator check.",
            "task_cooldown_seconds": 0,
            "global_cooldown_seconds": 0,
            "requires_human_resume": True,
        }
    if transient_failures > 0:
        delay_sec = min(3600, 60 * (2 ** min(transient_failures, 6)))
        return {
            "action": "EXPONENTIAL_RETRY",
            "reason": f"Transient failure #{transient_failures}; exponential retry in {delay_sec}s.",
            "task_cooldown_seconds": delay_sec,
            "global_cooldown_seconds": 0,
            "requires_human_resume": False,
        }
    return {
        "action": "HEALTHY",
        "reason": "No active rate-limit or transport backoff.",
        "task_cooldown_seconds": 0,
        "global_cooldown_seconds": 0,
        "requires_human_resume": False,
    }


def is_sound_silenced(
    evaluated_at: datetime,
    muted: bool = False,
    quiet_hours_enabled: bool = True,
    quiet_start_hhmm: str = "22:00",
    quiet_end_hhmm: str = "08:00",
) -> bool:
    """Check whether audio notifications should be suppressed during quiet hours."""
    if muted:
        return True
    if not quiet_hours_enabled:
        return False
    try:
        sh, sm = (int(x) for x in quiet_start_hhmm.split(":"))
        eh, em = (int(x) for x in quiet_end_hhmm.split(":"))
    except ValueError:
        return False
    start_m = sh * 60 + sm
    end_m = eh * 60 + em
    if start_m == end_m:
        return False
    cur_m = evaluated_at.hour * 60 + evaluated_at.minute
    return (start_m <= cur_m < end_m) if start_m < end_m else (cur_m >= start_m or cur_m < end_m)


def classify_slot_status(
    remaining_teu: int | None,
    availability_flag: bool,
    sailing_status: str,
    required_teu: int,
    low_stock_threshold: int = 3,
) -> SlotStatus:
    """Classify a sailing into SOLD_OUT / LOW_STOCK / AVAILABLE / UNKNOWN_AVAILABLE / CANCELLED."""
    status_upper = str(sailing_status or "OPEN").upper()
    if status_upper in ("CANCELLED", "BLANK_SAILING"):
        return "CANCELLED"
    if not availability_flag or status_upper == "NOT_OFFERED":
        return "SOLD_OUT"
    if remaining_teu is None:
        return "UNKNOWN_AVAILABLE"
    if remaining_teu < 0:
        raise ValueError(f"remaining_teu cannot be negative: {remaining_teu}")
    if remaining_teu == 0:
        return "SOLD_OUT"
    if remaining_teu < max(required_teu, low_stock_threshold):
        return "LOW_STOCK"
    return "AVAILABLE"


def _severity_rank(sev: AlertSeverity | None) -> int:
    return {"info": 1, "medium": 2, "high": 3, "critical": 4}.get(sev or "", 0)


def _parse_dt(iso_ts: str | None) -> datetime:
    if not iso_ts:
        return datetime(2026, 12, 28, 10, 0, tzinfo=timezone(timedelta(hours=8)))
    normalized = iso_ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone(timedelta(hours=8)))
    return dt


def evaluate_slot_snapshots(
    task: MonitorTaskConfig,
    previous_states: dict[str, SailingState],
    snapshots: list[SlotSnapshot],
    evaluated_at_iso: str = "2026-12-28T10:00:00+08:00",
    benchmark_rate_usd: float = 2450.0,
) -> dict[str, Any]:
    """Run stateful slot-transition detection, deduplication/cooldown, and alt-carrier ranking."""
    origin_code = normalize_port(task.origin)
    dest_code = normalize_port(task.destination)
    if origin_code == dest_code:
        raise ValueError("Origin and destination ports must differ.")
    start_dt = parse_iso_date(task.start_date)
    end_dt = parse_iso_date(task.end_date)
    if start_dt > end_dt:
        raise ValueError("Monitor start_date cannot be later than end_date.")
    if task.delta_threshold < 1:
        raise ValueError("delta_threshold must be a positive integer.")

    evaluated_dt = _parse_dt(evaluated_at_iso)
    sound_silenced = is_sound_silenced(
        evaluated_dt,
        muted=task.muted,
        quiet_hours_enabled=task.quiet_hours_enabled,
        quiet_start_hhmm=task.quiet_start_hhmm,
        quiet_end_hhmm=task.quiet_end_hhmm,
    )

    canonical_types = tuple(canonicalize_equipment(t) for t in task.equipment_types)
    any_type = "ANY" in canonical_types

    # 1. Prune expired states prior to task.start_date (prevents unbounded state growth)
    next_states: dict[str, SailingState] = {}
    pruned_count = 0
    for key, st in (previous_states or {}).items():
        if st.etd:
            try:
                if parse_iso_date(st.etd) < start_dt:
                    pruned_count += 1
                    continue
            except ValueError:
                pass
        next_states[key] = st

    alerts: list[SlotAlertEvent] = []
    board_rows: list[dict[str, Any]] = []
    filtered_out_count = 0

    for idx, snap in enumerate(snapshots):
        snap_origin = normalize_port(snap.origin)
        snap_dest = normalize_port(snap.destination)
        if snap_origin != origin_code or snap_dest != dest_code:
            raise ValueError(
                f"Snapshot lane {snap_origin}->{snap_dest} does not match task lane "
                f"{origin_code}->{dest_code}."
            )
        etd_dt = parse_iso_date(snap.etd)
        if snap.eta and snap.eta != "TBD":
            parse_iso_date(snap.eta)
        eq_type = canonicalize_equipment(snap.equipment_type)
        if etd_dt < start_dt or etd_dt > end_dt or (not any_type and eq_type not in canonical_types):
            filtered_out_count += 1
            continue

        rate_num = parse_rate_usd(snap.rate_usd)
        if task.max_rate_usd is not None and rate_num is not None and rate_num > task.max_rate_usd:
            filtered_out_count += 1
            continue

        required = int(
            task.required_quantities.get(
                eq_type,
                task.required_quantities.get("ANY", 1),
            )
        )
        if required < 1:
            raise ValueError(f"Required quantity for {eq_type} must be >= 1.")

        cur_status = classify_slot_status(
            remaining_teu=snap.remaining_teu,
            availability_flag=snap.availability_flag,
            sailing_status=snap.sailing_status,
            required_teu=required,
            low_stock_threshold=task.low_stock_threshold,
        )
        key = f"{snap.carrier_code}|{snap.vessel}|{snap.voyage}|{snap.etd}|{eq_type}"
        old = previous_states.get(key)
        prev_status: SlotStatus | Literal["NEW"] = old.status if old else "NEW"

        def _is_enough(space: int | None, status: SlotStatus, req: int = required) -> bool:
            if status in ("SOLD_OUT", "CANCELLED"):
                return False
            if space is None:
                return task.allow_unknown_available
            return space >= req

        cur_enough = _is_enough(snap.remaining_teu, cur_status)
        old_enough = _is_enough(old.remaining_teu, old.status) if old else False

        transition: TransitionType | None = None
        severity: AlertSeverity = "info"
        reason = ""
        next_step = "Continue scheduled monitoring."

        if cur_status == "CANCELLED" and prev_status != "CANCELLED":
            transition = "SAILING_CANCELLED"
            severity = "critical"
            reason = (
                f"Carrier blank sailing detected on {snap.carrier_code} {snap.vessel}/{snap.voyage}; "
                "primary allocation and standby slots are invalidated."
            )
            next_step = (
                "Trigger Scenario 03 triage: evaluate alternate carrier, split cargo, or selective "
                "sea-to-air with Manager approval."
            )
        elif cur_status == "SOLD_OUT" and old and prev_status in ("AVAILABLE", "LOW_STOCK"):
            transition = "SLOT_DEPLETED"
            severity = "critical"
            reason = (
                f"Capacity depleted ({prev_status} {old.remaining_teu} TEU -> SOLD_OUT 0 TEU) "
                f"on {snap.carrier_code} {snap.vessel}/{snap.voyage}."
            )
            next_step = (
                "Activate alternate carrier ranking or spot-slot check before cut-off; "
                "escalate to Supervisor if premium exceeds $35/order."
            )
        elif cur_status == "AVAILABLE" and (not old or prev_status in ("SOLD_OUT", "CANCELLED")):
            transition = "SLOT_RELEASED_SUFFICIENT"
            severity = "high"
            reason = (
                f"Fresh slot release: {prev_status} -> AVAILABLE ({snap.remaining_teu} TEU >= "
                f"required {required} TEU)."
            )
            next_step = (
                "Review freight rate & cut-off window; operator confirms booking manually "
                "(auto-booking disabled)."
            )
        elif cur_status == "LOW_STOCK" and old and prev_status == "SOLD_OUT":
            transition = "PARTIAL_RELEASE_LOW_STOCK"
            severity = "medium"
            reason = (
                f"Partial slot release detected: SOLD_OUT -> LOW_STOCK ({snap.remaining_teu} TEU; "
                f"required {required} TEU)."
            )
            next_step = (
                "Evaluate split shipment (Action E) or pair with alternate carrier for remainder."
            )
        elif cur_status == "AVAILABLE" and old and prev_status == "LOW_STOCK":
            transition = "STOCK_REPLENISHED_SUFFICIENT"
            severity = "high"
            reason = (
                f"Allocation replenished: LOW_STOCK ({old.remaining_teu} TEU) -> AVAILABLE "
                f"({snap.remaining_teu} TEU >= required {required} TEU)."
            )
            next_step = "Confirm allocation coverage and lock booking manually."
        elif cur_status == "LOW_STOCK" and old and prev_status == "AVAILABLE":
            transition = "STOCK_DROPPED_LOW"
            severity = "high"
            reason = (
                f"Remaining slots dropped below safety threshold: AVAILABLE ({old.remaining_teu} TEU) "
                f"-> LOW_STOCK ({snap.remaining_teu} TEU)."
            )
            next_step = "Prioritize high-risk orders and stage alternate carrier backup."
        elif (
            old
            and old.remaining_teu is None
            and isinstance(snap.remaining_teu, int)
            and cur_enough
        ):
            transition = "ALLOCATION_DISCLOSED"
            severity = "medium"
            reason = (
                f"Carrier disclosed exact allocation count: UNKNOWN -> {snap.remaining_teu} TEU "
                f"(meets required {required} TEU)."
            )
            next_step = "Verify rate breakdown and confirm container release."
        elif (
            cur_status == "UNKNOWN_AVAILABLE"
            and task.allow_unknown_available
            and (not old or not old_enough)
        ):
            transition = "UNKNOWN_AVAILABILITY_OPENED"
            severity = "medium"
            reason = (
                "Sailing marked available without disclosed exact box count "
                "(allow_unknown_available=true)."
            )
            next_step = "Manually verify remaining container count with carrier desk."
        elif (
            old
            and isinstance(old.reference_teu, int)
            and isinstance(snap.remaining_teu, int)
            and abs(snap.remaining_teu - old.reference_teu) >= task.delta_threshold
            and (old_enough or cur_enough)
        ):
            transition = "ALLOCATION_DELTA_CHANGED"
            delta_val = snap.remaining_teu - old.reference_teu
            severity = "medium" if delta_val < 0 else "info"
            direction = "increased" if delta_val > 0 else "decreased"
            reason = (
                f"Remaining allocation {direction} by {abs(delta_val)} TEU "
                f"({old.reference_teu} -> {snap.remaining_teu} TEU, threshold={task.delta_threshold})."
            )
            next_step = (
                "Accelerate booking lock before sell-out."
                if delta_val < 0
                else "Additional capacity headroom available."
            )

        suppressed = False
        if transition is not None and old and old.last_alert_at:
            last_dt = _parse_dt(old.last_alert_at)
            elapsed_min = (evaluated_dt - last_dt).total_seconds() / 60.0
            is_urgent_override = transition in (
                "SAILING_CANCELLED",
                "SLOT_DEPLETED",
                "SLOT_RELEASED_SUFFICIENT",
            )
            escalated = _severity_rank(severity) > _severity_rank(old.last_alert_severity)
            if 0 <= elapsed_min < task.cooldown_minutes and not is_urgent_override and not escalated:
                suppressed = True

        channels: list[str] = []
        if transition is not None and not suppressed:
            channels = ["ops_console", "desktop", "webhook_chat"]
            if not sound_silenced:
                channels.append("sound")

        if transition is not None:
            alerts.append(
                SlotAlertEvent(
                    alert_id=f"ALRT-{idx + 1:03d}-{snap.carrier_code}-{snap.voyage}",
                    sailing_key=key,
                    carrier_code=snap.carrier_code,
                    carrier_name=snap.carrier_name,
                    vessel=snap.vessel,
                    voyage=snap.voyage,
                    lane=f"{origin_code} -> {dest_code}",
                    etd=snap.etd,
                    eta=snap.eta,
                    equipment_type=eq_type,
                    previous_status=prev_status,
                    current_status=cur_status,
                    previous_teu=old.remaining_teu if old else None,
                    current_teu=snap.remaining_teu,
                    required_teu=required,
                    rate_usd=rate_num,
                    transition_type=transition,
                    severity=severity,
                    reason=reason,
                    suppressed_by_cooldown=suppressed,
                    channels_routed=channels,
                    sound_silenced=sound_silenced,
                    recommended_next_step=next_step,
                    evaluated_at=evaluated_at_iso,
                )
            )

        # Reference anchor only advances on emitted (non-suppressed) alert or first observation
        emitted = transition is not None and not suppressed
        next_ref = snap.remaining_teu if (emitted or old is None) else old.reference_teu
        next_alert_at = evaluated_at_iso if emitted else (old.last_alert_at if old else None)
        next_alert_sev = severity if emitted else (old.last_alert_severity if old else None)

        next_states[key] = SailingState(
            sailing_key=key,
            status=cur_status,
            remaining_teu=snap.remaining_teu,
            reference_teu=next_ref,
            last_rate_usd=rate_num,
            last_alert_at=next_alert_at,
            last_alert_severity=next_alert_sev,
            etd=snap.etd,
        )

        board_rows.append(
            {
                "sailing_key": key,
                "carrier_code": snap.carrier_code,
                "carrier_name": snap.carrier_name,
                "service_loop": snap.service_loop,
                "vessel": snap.vessel,
                "voyage": snap.voyage,
                "origin": origin_code,
                "destination": dest_code,
                "lane": f"{origin_code} -> {dest_code}",
                "etd": snap.etd,
                "eta": snap.eta,
                "equipment_type": eq_type,
                "remaining_teu": snap.remaining_teu,
                "required_teu": required,
                "rate_usd": rate_num,
                "rate_type": snap.rate_type,
                "transit_days": snap.transit_days,
                "reliability_score": snap.reliability_score,
                "previous_status": prev_status,
                "slot_status": cur_status,
                "captured_at": snap.captured_at,
            }
        )

    board_rows.sort(key=lambda r: (r["etd"], r["carrier_code"], r["equipment_type"]))

    primary_required = max(task.required_quantities.values(), default=1)
    alternatives = rank_alternative_carriers(
        board_rows=board_rows,
        required_teu=primary_required,
        benchmark_rate_usd=benchmark_rate_usd,
    )

    active_alerts = [a for a in alerts if not a.suppressed_by_cooldown]
    suppressed_alerts = [a for a in alerts if a.suppressed_by_cooldown]

    return {
        "schema_version": RADAR_SCHEMA_VERSION,
        "data_provenance": DATA_PROVENANCE_NOTICE,
        "read_only_monitoring": True,
        "auto_booking_enabled": False,
        "evaluated_at": evaluated_at_iso,
        "lane": f"{origin_code} -> {dest_code}",
        "summary": {
            "total_snapshots_received": len(snapshots),
            "monitored_sailings": len(board_rows),
            "filtered_out": filtered_out_count,
            "pruned_expired_states": pruned_count,
            "available_sailings": sum(1 for r in board_rows if r["slot_status"] == "AVAILABLE"),
            "low_stock_sailings": sum(1 for r in board_rows if r["slot_status"] == "LOW_STOCK"),
            "sold_out_sailings": sum(
                1 for r in board_rows if r["slot_status"] in ("SOLD_OUT", "CANCELLED")
            ),
            "active_alerts": len(active_alerts),
            "suppressed_by_cooldown": len(suppressed_alerts),
            "sound_silenced": sound_silenced,
        },
        "sailings": board_rows,
        "alerts": [asdict(a) for a in alerts],
        "alternative_carriers": [asdict(opt) for opt in alternatives],
        "next_states": {k: asdict(v) for k, v in next_states.items()},
    }


def rank_alternative_carriers(
    board_rows: list[dict[str, Any]],
    required_teu: int,
    benchmark_rate_usd: float = 2450.0,
) -> list[AlternativeCarrierOption]:
    """Score and rank feasible carriers by capacity coverage, freight rate, transit, reliability."""
    candidates: list[AlternativeCarrierOption] = []
    for row in board_rows:
        status = row["slot_status"]
        if status in ("SOLD_OUT", "CANCELLED"):
            continue
        rem = row["remaining_teu"]
        coverage = 0.65 if rem is None else min(1.0, float(rem) / max(1, required_teu))
        rate = row["rate_usd"]
        if rate is None:
            rate_score = 0.60
            rate_delta = None
        else:
            rate_delta = round(rate - benchmark_rate_usd, 2)
            # Lower rate than benchmark improves score; +50% premium drives score toward 0.2
            rel_premium = max(-0.25, min(0.80, (rate - benchmark_rate_usd) / max(1.0, benchmark_rate_usd)))
            rate_score = max(0.15, min(1.0, 0.85 - rel_premium * 0.85))

        transit_days = int(row.get("transit_days", 34))
        transit_score = max(0.20, min(1.0, 1.0 - max(0, transit_days - 28) * 0.04))
        reliability = float(row.get("reliability_score", 0.85))

        composite = round(
            100.0 * (0.35 * coverage + 0.30 * rate_score + 0.20 * reliability + 0.15 * transit_score),
            1,
        )

        # Approval tier mapped to per-container premium governance
        if rate_delta is None or rate_delta <= 150.0:
            approval_tier: Literal["Auto", "Supervisor", "Operations Manager"] = "Auto"
        elif rate_delta <= 500.0:
            approval_tier = "Supervisor"
        else:
            approval_tier = "Operations Manager"

        coverage_text = (
            "unverified count"
            if rem is None
            else f"{rem}/{required_teu} TEU ({round(coverage * 100)}% coverage)"
        )
        rate_text = (
            "contract restricted rate"
            if rate is None
            else f"${rate:,.0f}/FEU ({rate_delta:+.0f} vs benchmark)"
        )
        rationale = (
            f"{row['carrier_name']} ({row['service_loop']}) offers {coverage_text}, "
            f"{rate_text}, {transit_days}d transit, {round(reliability * 100)}% reliability."
        )

        candidates.append(
            AlternativeCarrierOption(
                carrier_code=row["carrier_code"],
                carrier_name=row["carrier_name"],
                service_loop=row["service_loop"],
                vessel=row["vessel"],
                voyage=row["voyage"],
                lane=row["lane"],
                etd=row["etd"],
                eta=row["eta"],
                equipment_type=row["equipment_type"],
                remaining_teu=rem,
                rate_usd=rate,
                rate_type=row.get("rate_type", "CONTRACT"),
                rate_delta_vs_benchmark_usd=rate_delta,
                transit_days=transit_days,
                reliability_score=reliability,
                composite_score=composite,
                coverage_ratio=round(coverage, 3),
                approval_tier=approval_tier,
                rationale=rationale,
            )
        )

    candidates.sort(
        key=lambda c: (
            -c.composite_score,
            c.rate_usd if c.rate_usd is not None else 1e9,
            c.transit_days,
            c.carrier_code,
        )
    )
    return candidates


def summarize_release_windows(
    hourly_buckets: dict[str, tuple[int, int]],
    reference_iso: str = "2026-12-28T10:00:00+08:00",
    window_days: int = 30,
) -> list[dict[str, Any]]:
    """Aggregate 30-day slot-opening hit rates by UTC+8 hour (port of monitor.js:summarize)."""
    ref_dt = _parse_dt(reference_iso).astimezone(timezone(timedelta(hours=8)))
    cutoff_prefix = (ref_dt - timedelta(days=window_days)).strftime("%Y-%m-%dT%H")
    hours: list[dict[str, Any]] = [
        {"hour_utc8": h, "observations": 0, "release_hits": 0} for h in range(24)
    ]
    for stamp, (obs, hits) in hourly_buckets.items():
        if stamp < cutoff_prefix or len(stamp) < 13:
            continue
        try:
            hour_idx = int(stamp[-2:])
        except ValueError:
            continue
        if 0 <= hour_idx < 24:
            hours[hour_idx]["observations"] += int(obs)
            hours[hour_idx]["release_hits"] += int(hits)

    active = []
    for item in hours:
        if item["observations"] > 0:
            item["hit_rate_pct"] = round(100.0 * item["release_hits"] / item["observations"], 1)
            active.append(item)
    active.sort(key=lambda x: (-x["release_hits"], -x["observations"], x["hour_utc8"]))
    return active


# =============================================================================
# Synthetic Tianjin -> Europe Slot Radar Feed
# =============================================================================


def get_synthetic_radar_feed(
    lane_filter: str | None = None,
    equipment_type: str | None = None,
    max_rate_usd: float | None = None,
) -> dict[str, Any]:
    """Return a realistic de-branded synthetic Carrier Slot Radar feed for CN->EU lanes."""
    # Default primary lane: Tianjin Xingang -> Hamburg (CNTXG -> DEHAM)
    # Optional secondary lane: Tianjin Xingang -> Rotterdam (CNTXG -> NLRTM)
    normalized_lane = (lane_filter or "CNTXG-DEHAM").upper().replace("->", "-").replace(" ", "")
    if normalized_lane not in ("CNTXG-DEHAM", "CNTXG-NLRTM"):
        raise ValueError("Unsupported lane_filter. Use 'CNTXG-DEHAM' or 'CNTXG-NLRTM'.")

    if normalized_lane == "CNTXG-DEHAM":
        origin, destination = "CNTXG", "DEHAM"
        benchmark = 2480.0
        prev_states = {
            "OCEAN-ALPHA|MV NORDIC POLARIS|648W|2027-01-04|40HQ": SailingState(
                sailing_key="OCEAN-ALPHA|MV NORDIC POLARIS|648W|2027-01-04|40HQ",
                status="AVAILABLE",
                remaining_teu=6,
                reference_teu=6,
                last_rate_usd=2480.0,
                etd="2027-01-04",
            ),
            "OCEAN-BETA|MV HANSEATIC CREST|219W|2027-01-05|40HQ": SailingState(
                sailing_key="OCEAN-BETA|MV HANSEATIC CREST|219W|2027-01-05|40HQ",
                status="SOLD_OUT",
                remaining_teu=0,
                reference_teu=0,
                last_rate_usd=2690.0,
                etd="2027-01-05",
            ),
            "OCEAN-GAMMA|MV BALTIC AURORA|804W|2027-01-04|40HQ": SailingState(
                sailing_key="OCEAN-GAMMA|MV BALTIC AURORA|804W|2027-01-04|40HQ",
                status="LOW_STOCK",
                remaining_teu=2,
                reference_teu=2,
                last_rate_usd=3150.0,
                etd="2027-01-04",
            ),
            "OCEAN-DELTA|MV BOHAI MERIDIAN|512W|2027-01-08|40HQ": SailingState(
                sailing_key="OCEAN-DELTA|MV BOHAI MERIDIAN|512W|2027-01-08|40HQ",
                status="AVAILABLE",
                remaining_teu=9,
                reference_teu=9,
                last_rate_usd=2390.0,
                etd="2027-01-08",
            ),
            "OCEAN-ALPHA|MV NORDIC ORION|649W|2027-01-11|20GP": SailingState(
                sailing_key="OCEAN-ALPHA|MV NORDIC ORION|649W|2027-01-11|20GP",
                status="SOLD_OUT",
                remaining_teu=0,
                reference_teu=0,
                last_rate_usd=1580.0,
                etd="2027-01-11",
            ),
        }
        snapshots = [
            SlotSnapshot(
                carrier_code="OCEAN-ALPHA",
                carrier_name="NorthSea Alpha Line",
                service_loop="AE-NORTH-1",
                vessel="MV NORDIC POLARIS",
                voyage="648W",
                origin="CNTXG",
                destination="DEHAM",
                etd="2027-01-04",
                eta="2027-02-06",
                equipment_type="40HQ",
                remaining_teu=0,
                rate_usd=2480.0,
                availability_flag=False,
                sailing_status="NOT_OFFERED",
                transit_days=33,
                reliability_score=0.88,
                rate_type="CONTRACT",
                captured_at="2026-12-28T10:15:00+08:00",
            ),
            SlotSnapshot(
                carrier_code="OCEAN-BETA",
                carrier_name="EuroBridge Maritime",
                service_loop="EU-EXPRESS-2",
                vessel="MV HANSEATIC CREST",
                voyage="219W",
                origin="CNTXG",
                destination="DEHAM",
                etd="2027-01-05",
                eta="2027-02-08",
                equipment_type="40HQ",
                remaining_teu=7,
                rate_usd=2690.0,
                availability_flag=True,
                sailing_status="OPEN",
                transit_days=34,
                reliability_score=0.91,
                rate_type="CONTRACT",
                captured_at="2026-12-28T10:15:00+08:00",
            ),
            SlotSnapshot(
                carrier_code="OCEAN-GAMMA",
                carrier_name="Baltic Star Container",
                service_loop="SPOT-DIRECT-1",
                vessel="MV BALTIC AURORA",
                voyage="804W",
                origin="CNTXG",
                destination="DEHAM",
                etd="2027-01-04",
                eta="2027-02-05",
                equipment_type="40HQ",
                remaining_teu=4,
                rate_usd=3150.0,
                availability_flag=True,
                sailing_status="OPEN",
                transit_days=32,
                reliability_score=0.84,
                rate_type="SPOT",
                captured_at="2026-12-28T10:15:00+08:00",
            ),
            SlotSnapshot(
                carrier_code="OCEAN-DELTA",
                carrier_name="SinoEuro Express",
                service_loop="NORTH-LOOP-4",
                vessel="MV BOHAI MERIDIAN",
                voyage="512W",
                origin="CNTXG",
                destination="DEHAM",
                etd="2027-01-08",
                eta="2027-02-14",
                equipment_type="40HQ",
                remaining_teu=6,
                rate_usd=2390.0,
                availability_flag=True,
                sailing_status="OPEN",
                transit_days=37,
                reliability_score=0.82,
                rate_type="CONTRACT",
                captured_at="2026-12-28T10:15:00+08:00",
            ),
            SlotSnapshot(
                carrier_code="OCEAN-ALPHA",
                carrier_name="NorthSea Alpha Line",
                service_loop="AE-NORTH-1",
                vessel="MV NORDIC ORION",
                voyage="649W",
                origin="CNTXG",
                destination="DEHAM",
                etd="2027-01-11",
                eta="2027-02-13",
                equipment_type="20GP",
                remaining_teu=2,
                rate_usd=1580.0,
                availability_flag=True,
                sailing_status="OPEN",
                transit_days=33,
                reliability_score=0.88,
                rate_type="CONTRACT",
                captured_at="2026-12-28T10:15:00+08:00",
            ),
        ]
        hourly_buckets = {
            "2026-12-22T09": (18, 6),
            "2026-12-24T10": (22, 9),
            "2026-12-26T14": (20, 5),
            "2026-12-27T16": (16, 4),
            "2026-12-28T09": (12, 3),
        }
    else:
        origin, destination = "CNTXG", "NLRTM"
        benchmark = 2420.0
        prev_states = {
            "OCEAN-ALPHA|MV NORTHGATE STAR|701W|2027-01-03|40HQ": SailingState(
                sailing_key="OCEAN-ALPHA|MV NORTHGATE STAR|701W|2027-01-03|40HQ",
                status="AVAILABLE",
                remaining_teu=5,
                reference_teu=5,
                last_rate_usd=2420.0,
                etd="2027-01-03",
            ),
            "OCEAN-BETA|MV RHINE CARRIER|308W|2027-01-06|40HQ": SailingState(
                sailing_key="OCEAN-BETA|MV RHINE CARRIER|308W|2027-01-06|40HQ",
                status="SOLD_OUT",
                remaining_teu=0,
                reference_teu=0,
                last_rate_usd=2620.0,
                etd="2027-01-06",
            ),
        }
        snapshots = [
            SlotSnapshot(
                carrier_code="OCEAN-ALPHA",
                carrier_name="NorthSea Alpha Line",
                service_loop="RTM-DIRECT-1",
                vessel="MV NORTHGATE STAR",
                voyage="701W",
                origin="CNTXG",
                destination="NLRTM",
                etd="2027-01-03",
                eta="2027-02-04",
                equipment_type="40HQ",
                remaining_teu=0,
                rate_usd=2420.0,
                availability_flag=False,
                sailing_status="CANCELLED",
                transit_days=32,
                reliability_score=0.87,
                rate_type="CONTRACT",
                captured_at="2026-12-28T10:15:00+08:00",
            ),
            SlotSnapshot(
                carrier_code="OCEAN-BETA",
                carrier_name="EuroBridge Maritime",
                service_loop="RTM-EXPRESS-2",
                vessel="MV RHINE CARRIER",
                voyage="308W",
                origin="CNTXG",
                destination="NLRTM",
                etd="2027-01-06",
                eta="2027-02-07",
                equipment_type="40HQ",
                remaining_teu=8,
                rate_usd=2620.0,
                availability_flag=True,
                sailing_status="OPEN",
                transit_days=32,
                reliability_score=0.90,
                rate_type="CONTRACT",
                captured_at="2026-12-28T10:15:00+08:00",
            ),
            SlotSnapshot(
                carrier_code="OCEAN-GAMMA",
                carrier_name="Baltic Star Container",
                service_loop="RTM-SPOT-1",
                vessel="MV MAAS HORIZON",
                voyage="915W",
                origin="CNTXG",
                destination="NLRTM",
                etd="2027-01-04",
                eta="2027-02-05",
                equipment_type="40HQ",
                remaining_teu=5,
                rate_usd=3080.0,
                availability_flag=True,
                sailing_status="OPEN",
                transit_days=32,
                reliability_score=0.85,
                rate_type="SPOT",
                captured_at="2026-12-28T10:15:00+08:00",
            ),
        ]
        hourly_buckets = {
            "2026-12-23T10": (19, 7),
            "2026-12-25T15": (17, 5),
            "2026-12-27T09": (15, 4),
        }

    eq_types = (canonicalize_equipment(equipment_type),) if equipment_type else ("ANY",)
    task = MonitorTaskConfig(
        task_id=f"RADAR-{normalized_lane}",
        name=f"Synthetic Export Watch ({origin} -> {destination})",
        origin=origin,
        destination=destination,
        start_date="2027-01-01",
        end_date="2027-01-20",
        equipment_types=eq_types,
        required_quantities={"40HQ": 4, "20GP": 3, "ANY": 4},
        delta_threshold=2,
        low_stock_threshold=3,
        max_rate_usd=max_rate_usd,
        allow_unknown_available=False,
        cooldown_minutes=30,
        poll_interval_minutes=5,
        quiet_hours_enabled=True,
        quiet_start_hhmm="22:00",
        quiet_end_hhmm="08:00",
    )

    result = evaluate_slot_snapshots(
        task=task,
        previous_states=prev_states,
        snapshots=snapshots,
        evaluated_at_iso="2026-12-28T10:15:00+08:00",
        benchmark_rate_usd=benchmark,
    )
    result["available_lanes"] = ["CNTXG-DEHAM", "CNTXG-NLRTM"]
    result["selected_lane"] = normalized_lane
    result["release_window_trends"] = summarize_release_windows(
        hourly_buckets=hourly_buckets,
        reference_iso="2026-12-28T10:15:00+08:00",
    )
    result["backoff_policy"] = compute_backoff_policy(consecutive_429=0, transient_failures=0)
    result["extension_contract"] = {
        "schema_version": RADAR_SCHEMA_VERSION,
        "ingest_endpoint": "POST /api/v1/freight/radar/evaluate",
        "security_guarantees": [
            "Read-only sailing & allocation snapshots; never stores carrier cookies or passwords.",
            "Never clicks booking submission buttons (auto_booking_enabled=false).",
            "Progressive HTTP 429 cooldown (3/5/7/10 min) with auto-pause at 5 consecutive limits.",
            "30-minute per-sailing alert deduplication and configurable quiet hours (22:00-08:00).",
        ],
    }
    return result


# =============================================================================
# 10-Step End-to-End Freight Forwarding Workflow
# =============================================================================


def get_freight_workflow() -> dict[str, Any]:
    """Return the complete 10-step freight forwarding workflow mapped to ChainCopilot."""
    steps: list[dict[str, Any]] = [
        {
            "step_number": 1,
            "step_id": "customer_inquiry",
            "name": "Customer Inquiry",
            "name_zh": "客户询盘",
            "phase": "Pre-Booking",
            "primary_owner": "Sales / Account Manager",
            "summary": (
                "Capture shipper lane, Incoterms, cargo dimensions/CBM, gross weight, "
                "readiness date, and target delivery window."
            ),
            "summary_zh": "收集客户起运港/目的港、贸易条款、货物体积/毛重、货好时间及期望交期。",
            "input_documents": [
                "Shipper Inquiry / RFQ",
                "Preliminary Packing List (CBM, weight, HS code)",
                "Target ETD & SLA Window",
            ],
            "chain_copilot_modules": ["Copilot"],
            "automated_actions": [
                "Normalize origin/destination ports to UN/LOCODE and validate equipment type.",
                "Flag hazardous/oversized or tight-cutoff inquiries against historical SOPs.",
            ],
            "human_approval_boundary": (
                "Sales confirms commercial credit standing, Incoterms responsibility, and special "
                "cargo acceptability with the shipper."
            ),
        },
        {
            "step_number": 2,
            "step_id": "quotation_pricing",
            "name": "Quotation & Pricing",
            "name_zh": "报价与核价",
            "phase": "Pre-Booking",
            "primary_owner": "Pricing Desk / Sales",
            "summary": (
                "Compare contract vs spot carrier buying rates, local origin/destination surcharges, "
                "and target gross margin before issuing a formal quote."
            ),
            "summary_zh": "核对合约运价与现货运价、起运/目的港杂费及目标毛利率后发出正式报价。",
            "input_documents": [
                "Carrier Buying Rate Card (Contract & Spot)",
                "Local THC / Customs / CFS Tariff",
                "Customer Margin Policy",
            ],
            "chain_copilot_modules": ["Radar", "Copilot"],
            "automated_actions": [
                "Pull live-like benchmark rate bands from Carrier Slot Radar.",
                "Draft transparent cost breakdown and margin check against lane floor.",
            ],
            "human_approval_boundary": (
                "Pricing Manager approves below-floor margin quotes or peak-season GRI waivers."
            ),
        },
        {
            "step_number": 3,
            "step_id": "booking_confirmation",
            "name": "Booking Confirmation",
            "name_zh": "订舱确认",
            "phase": "Pre-Booking",
            "primary_owner": "Customer Service (CS) / Ocean OP",
            "summary": (
                "Convert accepted quote into an official shipper booking order with cut-off dates "
                "(SI, VGM, customs, CY gate-in)."
            ),
            "summary_zh": "客户确认报价后生成正式托书与订舱计划，锁定截单、截港与截关节点。",
            "input_documents": [
                "Shipper Booking Note (S/O)",
                "Commercial Invoice & Packing List",
                "Vessel Cut-Off Calendar",
            ],
            "chain_copilot_modules": ["Copilot"],
            "automated_actions": [
                "Validate mandatory fields (consignee, HS code, weight, ETD window).",
                "Register shipment milestones into intraday operational queue.",
            ],
            "human_approval_boundary": (
                "CS/OP verifies customer booking signature and submits official carrier booking."
            ),
        },
        {
            "step_number": 4,
            "step_id": "carrier_capacity_check",
            "name": "Carrier Capacity Check",
            "name_zh": "承运人放舱与舱位核查",
            "phase": "Execution & Consolidation",
            "primary_owner": "Ocean Operations / Space Control",
            "summary": (
                "Continuously monitor carrier sailing slot windows, remaining TEU/FEU allocations, "
                "blank-sailing notices, and alternate carrier availability."
            ),
            "summary_zh": "持续监控船公司放舱窗口、剩余舱位跃迁、停航通知及备选船司运力。",
            "input_documents": [
                "Carrier Slot Snapshots (Extension / EDI Schema)",
                "Weekly Allocation Cap & Cutoff Schedule",
                "30-Day Release Window History",
            ],
            "chain_copilot_modules": ["Radar"],
            "automated_actions": [
                "Detect SOLD_OUT -> AVAILABLE / LOW_STOCK / CANCELLED transitions with cooldown dedup.",
                "Rank alternate carriers by coverage, rate delta, transit time, and reliability.",
            ],
            "human_approval_boundary": (
                "Read-only monitoring only: operator manually executes booking or carrier switch "
                "on carrier portal (auto-booking strictly disabled)."
            ),
        },
        {
            "step_number": 5,
            "step_id": "cargo_consolidation",
            "name": "Cargo Consolidation",
            "name_zh": "拼箱集货与舱单配载",
            "phase": "Execution & Consolidation",
            "primary_owner": "CFS Warehouse / Customs Broker",
            "summary": (
                "Consolidate multi-shipper LCL lots into containers, verify Master Manifest receipt "
                "before transmitting linked House Manifests, clear customs per house bill, and gate-in."
            ),
            "summary_zh": (
                "拼箱仓库集货装柜，严格按“先查主舱单接收 → 再发小票并Link → 全票申报完毕再集港 → "
                "进港自动触发运抵 → 全票放行装船”顺序执行。"
            ),
            "input_documents": [
                "CFS Warehouse Tally & Container Load Plan (CLP)",
                "Master Manifest (M-B/L) & House Manifests (H-B/L)",
                "Customs Declaration & Gate-In Arrival Receipt",
            ],
            "chain_copilot_modules": ["LCL"],
            "automated_actions": [
                "Optimize LCL container packing/CBM utilization and detect pre-gate manifest mismatches.",
                "Track weakest-link house-bill clearance status to prevent full-container hold.",
            ],
            "human_approval_boundary": (
                "Licensed customs broker signs declarations; Operations Supervisor authorizes "
                "pre-gate cut/re-stuffing or post-gate short-ship / rollover decisions."
            ),
        },
        {
            "step_number": 6,
            "step_id": "risk_prediction",
            "name": "Risk Prediction",
            "name_zh": "履约延误风险预测",
            "phase": "Intelligence & Optimization",
            "primary_owner": "Risk Analytics / Control Tower",
            "summary": (
                "Score every shipment with calibrated delay probability and decompose actionable vs "
                "contextual risk drivers before cut-off."
            ),
            "summary_zh": "使用校准后的 XGBoost 模型输出单票延误概率，并拆解可控/环境 SHAP 风险因子。",
            "input_documents": [
                "Enriched Order Feature Vector (strictly pre-cutoff, zero leakage)",
                "Calibrated XGBoost Bundle & SHAP Explainer",
                "Lane Congestion & Cutoff Signals",
            ],
            "chain_copilot_modules": ["XGBoost+SHAP"],
            "automated_actions": [
                "Compute calibrated late-delivery probability and assign Low/Medium/High risk tier.",
                "Produce Actionable vs Contextual SHAP breakdown with associational caveats.",
            ],
            "human_approval_boundary": (
                "Model outputs advisory risk scores only; operators validate VIP urgency and "
                "non-tabular customer context before escalating."
            ),
        },
        {
            "step_number": 7,
            "step_id": "exception_management",
            "name": "Exception Management",
            "name_zh": "异常响应与处置",
            "phase": "Intelligence & Optimization",
            "primary_owner": "Exception Desk / Ocean OP",
            "summary": (
                "Triage live disruptions—slot rollovers, customs inspections, blank sailings, "
                "and demand spikes—into structured remediation candidates."
            ),
            "summary_zh": "对爆舱甩柜、海关查验、船期取消与突发订单激增进行分级响应，生成结构化备选动作。",
            "input_documents": [
                "Slot Radar Transition Alerts",
                "Customs Inspection / Rollover Notices",
                "SOP-02 Exception Playbook (Hybrid RAG)",
            ],
            "chain_copilot_modules": ["Radar", "LCL", "Copilot"],
            "automated_actions": [
                "Map disruptions to structured Actions A-F (Standby, Switch Carrier, Spot, Defer, Split, Air).",
                "Retrieve SOP clauses via Hybrid RAG with raw-score abstention guardrails.",
            ],
            "human_approval_boundary": (
                "CS communicates disruption impact to shippers; customer written consent required "
                "before passing through spot or air surcharges."
            ),
        },
        {
            "step_number": 8,
            "step_id": "optimization",
            "name": "Optimization",
            "name_zh": "约束优化与鲁棒缓冲",
            "phase": "Intelligence & Optimization",
            "primary_owner": "Operations Research / Planning",
            "summary": (
                "Jointly optimize daily remediation across all affected orders under slot, CBM, "
                "air chargeable-weight, budget, and approval-count constraints."
            ),
            "summary_zh": "在舱位、体积、空运计费重、日预算与审批上限约束下，联合求解最优补救与预留方案。",
            "input_documents": [
                "Daily At-Risk Order Batch & SLA Penalties",
                "Carrier Pool Caps & Remediation Rate Table",
                "Stage-1 Pre-Booking MILP / CVaR95 Parameters",
            ],
            "chain_copilot_modules": ["CP-SAT+CVaR"],
            "automated_actions": [
                "Solve daily OR-Tools CP-SAT assignment respecting all resource and approval caps.",
                "Quantify cost, fulfillment, net gross margin, and CVaR95 tail risk across options.",
            ],
            "human_approval_boundary": (
                "Planner reviews trade-offs and negative-margin/blank-sailing caveats; solver "
                "cannot override budget caps or commit capital autonomously."
            ),
        },
        {
            "step_number": 9,
            "step_id": "human_approval",
            "name": "Human Approval",
            "name_zh": "人工复核与分级审批",
            "phase": "Governance & Review",
            "primary_owner": "Operations Supervisor / Branch Manager",
            "summary": (
                "Enforce tiered financial and operational governance before executing carrier "
                "switches, spot purchases, cargo splits, or sea-to-air conversions."
            ),
            "summary_zh": "按分级权限执行审批门禁，高额现货买舱、换船、拆票与海运转空运必须人工签批。",
            "input_documents": [
                "5-Part Decision Packet (What Happened / Options / Why / Risks / Approvals)",
                "SOP-02 Approval Matrix (<= $35 Auto, <= $150 Supervisor, > $150 Manager)",
                "Customer Surcharge Confirmation Email",
            ],
            "chain_copilot_modules": ["Copilot", "CP-SAT+CVaR"],
            "automated_actions": [
                "Assemble auditable 5-part decision card with explicit risk disclosures.",
                "Log approver identity, timestamp, and rationale for compliance audit.",
            ],
            "human_approval_boundary": (
                "Mandatory human sign-off for any Spot/Air conversion, carrier switch exceeding "
                "threshold, blank-sailing re-routing, or customer-facing commercial concession."
            ),
        },
        {
            "step_number": 10,
            "step_id": "post_shipment_review",
            "name": "Post-Shipment Review",
            "name_zh": "出运复盘与审计追踪",
            "phase": "Governance & Review",
            "primary_owner": "Operations Analytics / Quality Assurance",
            "summary": (
                "Reconcile actual vs forecasted cost, fulfillment rate, carrier schedule reliability, "
                "and preserve both positive and negative outcomes for calibration."
            ),
            "summary_zh": "核对实际成本、履约率、毛利变化与船司准班率，完整留存正负面发现用于模型迭代。",
            "input_documents": [
                "Final Carrier Invoice & Demurrage/Detention Ledger",
                "Actual ATA / POD Milestones",
                "Frozen Audit Snapshots & Decision Logs",
            ],
            "chain_copilot_modules": ["Radar", "XGBoost+SHAP", "CP-SAT+CVaR"],
            "automated_actions": [
                "Update 30-day carrier slot release trends and schedule reliability scores.",
                "Generate reproducible audit reports with explicit parameter & scope disclosures.",
            ],
            "human_approval_boundary": (
                "Branch leadership reviews quarterly carrier allocations and approves any change "
                "to SOP approval thresholds or pre-booking commitments."
            ),
        },
    ]

    return {
        "workflow_version": "v2.6",
        "total_steps": len(steps),
        "lane_context": "Tianjin Xingang (CNTXG) -> Europe (DEHAM / NLRTM) Export LCL/FCL",
        "lcl_customs_gate_rule": (
            "Master Manifest -> Verify Receipt & Link House Manifests -> Clear All House Bills "
            "-> Terminal Gate-In (Auto Arrival Report) -> Full-Container Release -> Vessel Loading"
        ),
        "approval_governance_note": (
            "Illustrative Tianjin-Europe LCL approval tiers adapted from SOP-02: "
            "<= $35/order Auto, $35-$150/order Supervisor, > $150/order Operations Manager; "
            "all carrier bookings and sea-to-air conversions remain human-executed."
        ),
        "steps": steps,
    }


# =============================================================================
# 3 One-Click Demo Scenarios (V2.6 & V2.7 — Strict 5-Part Decision Structure)
# =============================================================================


def _build_demo_scenarios() -> list[dict[str, Any]]:
    return [
        {
            "scenario_id": "scenario_01_capacity_shortage",
            "code": "SCENARIO-01",
            "title": "Capacity Shortage — Tianjin to Hamburg Slot Depletion",
            "title_zh": "场景 01：舱位不足（天津新港 → 汉堡爆舱预警）",
            "category": "capacity_shortage",
            "lane": "CNTXG -> DEHAM",
            "workflow_steps_triggered": [4, 6, 7, 8, 9],
            "chain_copilot_modules": ["Radar", "XGBoost+SHAP", "CP-SAT+CVaR", "Copilot"],
            "is_illustrative_case": True,
            "audit_grounding": (
                "Grounded in V2.5 isolated retrospective audit (`docs/audit/cvar_isolation_95a77d0.md` "
                "& `policy_ablation_95a77d0.md`, `slot_reduction` -50% stress over 147 test days / "
                "9,766 orders): unmitigated fulfillment drops to 43.07% (-15.89% margin, $24,463.43/day), "
                "whereas CP-SAT + proactive allocation recovers 95.44% fulfillment (+2.39% to +2.46% margin, "
                "$20,591-$20,605/day, CVaR95 $74,674-$74,928 vs $91,338 unmitigated)."
            ),
            "what_happened": {
                "headline": "Primary carrier OCEAN-ALPHA dropped from 6 TEU to SOLD_OUT 72 hours before cut-off.",
                "headline_zh": "主船司 OCEAN-ALPHA 截港前 72 小时余舱由 6 TEU 骤降至 0（SOLD_OUT），触发放舱雷达严重告警。",
                "summary": (
                    "Carrier Slot Radar detected an abrupt SOLD_OUT transition on OCEAN-ALPHA "
                    "(MV NORDIC POLARIS / 648W, ETD 2027-01-04) on CNTXG -> DEHAM. Simultaneously, "
                    "6 high-priority export orders (4× 40HQ equivalent / 22.8 CBM LCL + FCL mix, "
                    "calibrated delay risk 0.78-0.91) lost primary space. Meanwhile, OCEAN-BETA opened "
                    "7 TEU at +$210/FEU (+1 day ETD) and OCEAN-GAMMA has 4 TEU spot capacity at +$670/FEU."
                ),
                "trigger_source": "Carrier Slot Radar (`SLOT_DEPLETED` critical transition) + XGBoost High-Risk Triage",
                "lane": "CNTXG -> DEHAM",
                "affected_volume": "6 priority shipments (4 FEU / 22.8 CBM equivalent)",
                "baseline_impact": (
                    "Unmitigated rollover risks 43.07% lane fulfillment and -15.89% net margin "
                    "(V2.5 `slot_reduction` audit benchmark)."
                ),
            },
            "options": [
                {
                    "option_id": "opt_switch_carrier",
                    "label": "Option B: Switch to Alternate Carrier (OCEAN-BETA)",
                    "label_zh": "方案 B：更换至备选船司 OCEAN-BETA（推荐）",
                    "action_code": "B",
                    "recommended": True,
                    "estimated_cost_usd": 20591.27,
                    "cost_delta_vs_baseline_usd": -3872.16,
                    "incremental_surcharge_usd": 840.0,
                    "transit_delta_days": 1,
                    "expected_fulfillment_pct": 95.44,
                    "expected_margin_pct": 2.46,
                    "cvar95_risk_usd": 74674.32,
                    "approval_level": "Supervisor",
                    "pros": [
                        "OCEAN-BETA just released 7 TEU (100% coverage of 4 FEU need) with 91% reliability.",
                        "Preserves positive net margin (+2.46% in V2.5 `slot_reduction` benchmark) while cutting CVaR95 by $16,664 vs no-action.",
                        "Incremental surcharge ($210/FEU) is 69% cheaper than spot ocean slots.",
                    ],
                    "cons": [
                        "ETD shifts by +1 day (2027-01-05), requiring warehouse transfer and new S/O issuance.",
                        "Consumes supervisor approval quota (`max_supervisor_approvals=8/day` in CP-SAT).",
                    ],
                },
                {
                    "option_id": "opt_buy_spot_slots",
                    "label": "Option C: Purchase Spot Ocean Slots (OCEAN-GAMMA)",
                    "label_zh": "方案 C：采购现货舱位 OCEAN-GAMMA",
                    "action_code": "C",
                    "recommended": False,
                    "estimated_cost_usd": 21894.99,
                    "cost_delta_vs_baseline_usd": -2568.44,
                    "incremental_surcharge_usd": 2680.0,
                    "transit_delta_days": 0,
                    "expected_fulfillment_pct": 93.80,
                    "expected_margin_pct": -0.85,
                    "cvar95_risk_usd": 79735.72,
                    "approval_level": "Operations Manager",
                    "pros": [
                        "Preserves exact 2027-01-04 departure date (0-day ETD slip) for zero-tolerance VIP cargo.",
                        "Avoids waiting for secondary contract confirmation.",
                    ],
                    "cons": [
                        "Spot premium (+$670/FEU, $2,680 batch surcharge) erodes lane margin into negative territory unless customer co-pays.",
                        "Triggers Operations Manager sign-off and tightly consumes the $1,200/day remediation budget cap.",
                    ],
                },
                {
                    "option_id": "opt_defer_next_sailing",
                    "label": "Option D: Defer to Next Weekly Sailing (OCEAN-DELTA)",
                    "label_zh": "方案 D：顺延至下一周船期 OCEAN-DELTA",
                    "action_code": "D",
                    "recommended": False,
                    "estimated_cost_usd": 22258.16,
                    "cost_delta_vs_baseline_usd": -2205.27,
                    "incremental_surcharge_usd": -360.0,
                    "transit_delta_days": 7,
                    "expected_fulfillment_pct": 72.89,
                    "expected_margin_pct": -5.44,
                    "cvar95_risk_usd": 81063.45,
                    "approval_level": "Auto",
                    "pros": [
                        "Lowest buying freight rate (-$90/FEU below benchmark) with 6 TEU open.",
                        "No spot surcharge approval friction.",
                    ],
                    "cons": [
                        "+7 day ETD/transit slip breaches First-Class / Priority SLA promises.",
                        "High downstream penalty and customer churn risk (mirrors Policy D zero-buffer drop to 72.89%).",
                    ],
                },
                {
                    "option_id": "opt_no_remediation",
                    "label": "Baseline A: No Remediation (Wait Rollover)",
                    "label_zh": "基线 A：不补救（被动甩柜）",
                    "action_code": "A_NONE",
                    "recommended": False,
                    "estimated_cost_usd": 24463.43,
                    "cost_delta_vs_baseline_usd": 0.0,
                    "incremental_surcharge_usd": 0.0,
                    "transit_delta_days": 14,
                    "expected_fulfillment_pct": 43.07,
                    "expected_margin_pct": -15.89,
                    "cvar95_risk_usd": 91338.02,
                    "approval_level": "Auto",
                    "pros": ["Zero immediate operational rework or spot spend."],
                    "cons": [
                        "Severe SLA failure: 56.93% unfulfilled ratio and -15.89% net gross margin.",
                        "Highest tail risk (CVaR95 $91,338.02/day).",
                    ],
                },
            ],
            "why_recommended": {
                "recommended_option_id": "opt_switch_carrier",
                "recommended_option_label": "Option B: Switch to Alternate Carrier (OCEAN-BETA)",
                "rationale_points": [
                    "Carrier Slot Radar verified fresh 7 TEU release on OCEAN-BETA (composite score #1, 91% reliability) with only +1 day ETD shift.",
                    "Saves $1,840 in immediate batch surcharges compared with OCEAN-GAMMA spot slots while avoiding Option D's +7 day SLA breach.",
                    "Consistent with V2.5 isolated `slot_reduction` evidence: structured CP-SAT carrier/buffer reallocation lifts fulfillment from 43.07% to 95.44% (+52.37 pp) and swings net margin from -15.89% to +2.46%.",
                ],
                "evidence_metrics": {
                    "audit_source": "docs/audit/cvar_isolation_95a77d0.md (slot_reduction, 147 test days)",
                    "fulfillment_gain_vs_no_action_pp": 52.37,
                    "daily_cost_reduction_vs_no_action_usd": 3872.16,
                    "cvar95_reduction_vs_no_action_usd": 16663.70,
                },
            },
            "risks_borne": [
                "Short-window booking race: OCEAN-BETA's 7 TEU release is non-binding until manually booked on carrier portal; slots may sell out within 15-30 minutes.",
                "LCL customs re-linking risk: Switching carrier requires cancelling old Master Manifest link and re-linking House Manifests before terminal gate-in.",
                "Illustrative rate caveat: Buying/selling spreads and SOP-02-adapted $35/$150 approval tiers are illustrative Tianjin-Europe parameters pending live branch rate cards.",
            ],
            "human_approvals": [
                {
                    "approval_id": "APR-S1-01",
                    "role": "Ocean Operations Supervisor",
                    "decision_item": "Approve carrier switch to OCEAN-BETA (+$210/FEU buying delta) and S/O re-issuance.",
                    "threshold_or_trigger": "Remediation surcharge $35-$150/order or carrier change within 72h of cut-off",
                    "why_human_required": "Must verify CFS drayage slot availability and update booking allocation ledger.",
                    "cannot_auto_execute": True,
                },
                {
                    "approval_id": "APR-S1-02",
                    "role": "Customer Service / Key Account Owner",
                    "decision_item": "Notify shipper of +1 day ETD shift (Jan 4 -> Jan 5) and confirm B/L vessel update.",
                    "threshold_or_trigger": "Any vessel/ETD amendment after Booking Confirmation",
                    "why_human_required": "Letter of Credit (L/C) shipments may have strict latest-shipment-date clauses.",
                    "cannot_auto_execute": True,
                },
                {
                    "approval_id": "APR-S1-03",
                    "role": "Customs Broker / CFS Dispatcher",
                    "decision_item": "Verify new Master Manifest receipt before re-linking LCL House Manifests prior to gate-in.",
                    "threshold_or_trigger": "Pre-gate carrier reassignment on consolidated LCL container",
                    "why_human_required": "Prevent customs arrival mismatch that would lock the entire consolidated container at terminal.",
                    "cannot_auto_execute": True,
                },
            ],
        },
        {
            "scenario_id": "scenario_02_demand_surge",
            "code": "SCENARIO-02",
            "title": "Demand Surge — Dynamic Dispatch vs Pre-Booked Standby Buffer",
            "title_zh": "场景 02：突发批量订单激增（动态调度 vs 预留舱位权衡）",
            "category": "demand_surge",
            "lane": "CNTXG -> NLRTM / DEHAM",
            "workflow_steps_triggered": [3, 4, 6, 8, 9],
            "chain_copilot_modules": ["Radar", "XGBoost+SHAP", "CP-SAT+CVaR", "Copilot"],
            "is_illustrative_case": False,
            "audit_grounding": (
                "Directly reflects V2.5 isolated & 7-policy ablation audits "
                "(`docs/audit/cvar_isolation_95a77d0.md`, `policy_ablation_95a77d0.md`, "
                "`cvar_weight_diagnostic_95a77d0.md`) on 147 interior DataCo test days (9,766 orders) "
                "under `demand_surge` (1.56x / 2.20x intraday volume shock)."
            ),
            "what_happened": {
                "headline": "Intraday export demand surged 1.56x-2.20x above baseline, saturating primary container pools.",
                "headline_zh": "日内出口订舱量突发激增 1.56x–2.20x，常规主舱池全面超载，未干预履约率跌破 50%。",
                "summary": (
                    "An unexpected wave of European replenishment orders pushed daily volume 56%-120% "
                    "above nominal Tianjin-to-Europe capacity (Primary slot caps 60/35/35/8 and daily "
                    "remediation budget $1,200). Operations must decide whether pre-booked standby "
                    "capacity (`standby=24`, $192/day standing fee) paired with daily CP-SAT optimization "
                    "justifies its commitment compared with zero-reservation dynamic CP-SAT dispatch."
                ),
                "trigger_source": "Intraday Booking Queue Surge + XGBoost High-Risk Spike + CP-SAT Capacity Saturation",
                "lane": "CNTXG -> NLRTM / DEHAM",
                "affected_volume": "147-day retrospective stress benchmark (surge days at 1.56x-2.20x order volume)",
                "baseline_impact": (
                    "No-remediation baseline collapses to 49.35% fulfillment, $40,233.95/day mean cost, "
                    "$165,723.59 CVaR95, and -13.09% net gross margin."
                ),
            },
            "options": [
                {
                    "option_id": "opt_prebooked_cpsat",
                    "label": "Policy E/F/G: Pre-Booked Standby (24 slots, $192/day) + Daily CP-SAT",
                    "label_zh": "方案 E/F/G：预留 Standby 舱位（24槽/$192日）+ 每日 CP-SAT 联合优化（推荐）",
                    "action_code": "E_F_G",
                    "recommended": True,
                    "estimated_cost_usd": 35676.61,
                    "cost_delta_vs_baseline_usd": -4557.34,
                    "incremental_surcharge_usd": 192.0,
                    "transit_delta_days": 3,
                    "expected_fulfillment_pct": 85.50,
                    "expected_margin_pct": -0.28,
                    "cvar95_risk_usd": 148069.99,
                    "approval_level": "Operations Manager",
                    "pros": [
                        "Cuts daily mean cost by $1,575.85/day (-$231,651 over 147 days) vs zero-booking CP-SAT (Policy D).",
                        "Lifts surge fulfillment from 75.03% (Policy D) to 85.50% (+10.47 pp) and reduces CVaR95 by $6,415.98/day.",
                        "Narrows net gross margin loss from -4.71% (Policy D) and -13.09% (Policy A) to -0.28% (-0.23% in isolation run).",
                    ],
                    "cons": [
                        "HONEST NEGATIVE FINDING: Net gross margin remains slightly negative (-0.23% to -0.28%) under severe demand surge; pre-booking does NOT make surge days profitable.",
                        "HONEST NEGATIVE FINDING: Policies E (mean forecast), F (stochastic alpha=0), and G (CVaR alpha=0.50/0.85) all hit the exact same upper-bound corner `standby=24`—zero evidence that CVaR risk weights beat simple mean forecast on this dataset.",
                        "Commits $192/day standing fee regardless of daily volume.",
                    ],
                },
                {
                    "option_id": "opt_dynamic_cpsat_only",
                    "label": "Policy D: Dynamic Daily CP-SAT Only (Zero Pre-Booking)",
                    "label_zh": "方案 D：仅动态 CP-SAT 调度（零预留舱位）",
                    "action_code": "D_ONLY",
                    "recommended": False,
                    "estimated_cost_usd": 37252.46,
                    "cost_delta_vs_baseline_usd": -2981.49,
                    "incremental_surcharge_usd": 0.0,
                    "transit_delta_days": 4,
                    "expected_fulfillment_pct": 75.03,
                    "expected_margin_pct": -4.71,
                    "cvar95_risk_usd": 154485.97,
                    "approval_level": "Supervisor",
                    "pros": [
                        "Zero fixed daily standby commitment ($0 standing fee).",
                        "Still beats rule-based Policy B ($37,944.08/day) and greedy Policy C ($38,543.85/day) on total cost.",
                    ],
                    "cons": [
                        "Leaves 24.97% of surge orders unfulfilled when primary and remediation pools exhaust.",
                        "Costs $231,650.58 more over 147 days than Policy E/F/G and suffers -4.71% net margin.",
                    ],
                },
                {
                    "option_id": "opt_static_heuristic",
                    "label": "Policy B / Static Heuristic: Fixed Priority Rule (A->B->D->E->C->F)",
                    "label_zh": "方案 B：固定顺序启发式规则（无优化器/无预留）",
                    "action_code": "B_RULE",
                    "recommended": False,
                    "estimated_cost_usd": 37944.08,
                    "cost_delta_vs_baseline_usd": -2289.87,
                    "incremental_surcharge_usd": 0.0,
                    "transit_delta_days": 4,
                    "expected_fulfillment_pct": 76.41,
                    "expected_margin_pct": -6.66,
                    "cvar95_risk_usd": 160553.81,
                    "approval_level": "Auto",
                    "pros": [
                        "Sub-second execution (~0.28s across 147 days) with transparent FIFO rules.",
                        "Note: Greedy marginal-saving Policy C actually performed worse ($38,543.85/day, 62.78% fulfillment)—proving higher complexity is not automatically better.",
                    ],
                    "cons": [
                        "Higher tail risk ($160,553.81 CVaR95) and -6.66% net margin.",
                        "First-come ordering wastes scarce budget on low-penalty shipments.",
                    ],
                },
                {
                    "option_id": "opt_no_action_surge",
                    "label": "Policy A: No Remediation Baseline",
                    "label_zh": "基线 A：不补救对照",
                    "action_code": "A_NONE",
                    "recommended": False,
                    "estimated_cost_usd": 40233.95,
                    "cost_delta_vs_baseline_usd": 0.0,
                    "incremental_surcharge_usd": 0.0,
                    "transit_delta_days": 10,
                    "expected_fulfillment_pct": 49.35,
                    "expected_margin_pct": -13.09,
                    "cvar95_risk_usd": 165723.59,
                    "approval_level": "Auto",
                    "pros": ["Reference baseline with zero remediation overhead."],
                    "cons": [
                        "50.65% unfulfilled order ratio and -$684,760.57 cumulative gross loss over 147 days."
                    ],
                },
            ],
            "why_recommended": {
                "recommended_option_id": "opt_prebooked_cpsat",
                "recommended_option_label": "Policy E/F/G: Pre-Booked Standby (24 slots, $192/day) + Daily CP-SAT",
                "rationale_points": [
                    "In the 147-day isolated ablation (`policy_ablation_95a77d0.md`), combining 24 standby slots ($192/day) with daily CP-SAT saves $1,575.85/day (-$231.7k total) over zero-booking CP-SAT (Policy D) and improves fulfillment by +10.47 pp (75.03% -> 85.50%).",
                    "Diagnostic audit (`cvar_weight_diagnostic_95a77d0.md`) confirms why standby hits its upper bound of 24: adding the 24th slot costs $8/day but yields -$63.38/day expected Stage-2 savings and -$523.97/day CVaR95 reduction.",
                    "We explicitly credit the gain to the combined `paid standby buffer + CP-SAT` bundle rather than claiming CVaR risk-weight superiority, because E, F, and G produced identical bookings on this dataset.",
                ],
                "evidence_metrics": {
                    "audit_source": "docs/audit/policy_ablation_95a77d0.md & cvar_isolation_95a77d0.md (demand_surge)",
                    "cost_saving_vs_policy_d_usd_per_day": 1575.85,
                    "fulfillment_gain_vs_policy_d_pp": 10.47,
                    "net_margin_pct_ablation_efg": -0.28,
                    "net_margin_pct_isolation_locked": -0.23,
                },
            },
            "risks_borne": [
                "Negative-margin reality: Even the best evaluated policy (E/F/G) remains slightly negative in net gross margin (-0.23% isolation / -0.28% ablation) during extreme demand surges unless commercial peak-season surcharges (PSS) are passed to shippers.",
                "Confounded ablation boundary (D -> E): Policy E introduces both a mean forecast and paid standby resources ($192/day) simultaneously; gains cannot be attributed solely to forecasting.",
                "Plateau & budget truncation: Under the $1,200/day remediation budget and integer constraints, risk weights alpha=0.50/0.85 cannot unlock spot reservations (LP optimum spot=0.114 truncates to 0), yielding zero extra gain over alpha=0.",
                "End-of-day batch lookahead caveat: Policies D-G optimize over the full day's arrivals at end-of-day and do not constitute an online real-time no-lookahead proof.",
            ],
            "human_approvals": [
                {
                    "approval_id": "APR-S2-01",
                    "role": "Branch / Trade-Lane Manager",
                    "decision_item": "Authorize recurring standby capacity commitment ($192/day for 24 slots) with carrier.",
                    "threshold_or_trigger": "Any recurring paid capacity reservation or monthly dead-freight exposure",
                    "why_human_required": "Standing commitments carry contractual utilization and cancellation risk.",
                    "cannot_auto_execute": True,
                },
                {
                    "approval_id": "APR-S2-02",
                    "role": "Pricing / Commercial Director",
                    "decision_item": "Decide whether to trigger Peak Season Surcharge (PSS) or selective order rationing to protect margin.",
                    "threshold_or_trigger": "Projected lane net gross margin < 0% under demand surge",
                    "why_human_required": "Solver minimizes cost under fixed contracted revenue; commercial repricing is a management decision.",
                    "cannot_auto_execute": True,
                },
                {
                    "approval_id": "APR-S2-03",
                    "role": "Operations Supervisor",
                    "decision_item": "Approve temporary daily remediation budget lift (above $1,200/day) if VIP spot slots are required.",
                    "threshold_or_trigger": "Daily remediation spend reaches $1,200 ceiling",
                    "why_human_required": "Diagnostic CF3 proved even +$50/day budget unlocks spot reservation under high risk aversion.",
                    "cannot_auto_execute": True,
                },
            ],
        },
        {
            "scenario_id": "scenario_03_sailing_cancellation",
            "code": "SCENARIO-03",
            "title": "Sailing Cancellation — Defer, Split, and Sea-to-Air Trade-Off",
            "title_zh": "场景 03：船期取消（延期、拆票与海运转空运权衡）",
            "category": "sailing_cancellation",
            "lane": "CNTXG -> NLRTM / DEHAM",
            "workflow_steps_triggered": [4, 5, 7, 8, 9],
            "chain_copilot_modules": ["Radar", "LCL", "XGBoost+SHAP", "CP-SAT+CVaR", "Copilot"],
            "is_illustrative_case": False,
            "audit_grounding": (
                "Explicitly preserves the V2.5/V2.6 negative finding from `docs/audit/cvar_isolation_95a77d0.md` "
                "& `cvar_weight_diagnostic_95a77d0.md`: pre-booked standby slots are tied to the cancelled "
                "primary sailing and fail structurally on blank-sailing days. In `cvar_isolation_95a77d0.md`, "
                "the locked standby policy had WORSE mean daily cost ($20,901.41 vs $20,834.57), WORSE CVaR95 "
                "($78,403.97 vs $77,834.01), and LOWER net margin (+0.99% vs +1.30%) than static heuristic."
            ),
            "what_happened": {
                "headline": "Carrier announced a blank sailing on CNTXG -> NLRTM 48 hours before cut-off, wiping out primary and standby ocean slots.",
                "headline_zh": "船公司截港前 48 小时突发停航通知（Blank Sailing），主舱与原船 Standby 预留舱位同步失效。",
                "summary": (
                    "Carrier Slot Radar flagged OCEAN-ALPHA (MV NORTHGATE STAR / 701W) as `CANCELLED`. "
                    "Because pre-booked standby buffers belong to the same cancelled sailing, they provide "
                    "zero relief on cancellation day. Operations must triage urgent automotive/medical LCL "
                    "lots against non-urgent retail freight across alternate ocean, split cargo, next-week "
                    "deferral, and selective sea-to-air conversion."
                ),
                "trigger_source": "Carrier Blank-Sailing Notice (`SAILING_CANCELLED`) + LCL Cut-Off Triage",
                "lane": "CNTXG -> NLRTM",
                "affected_volume": "Full weekly sailing allocation (~18-24 at-risk orders; 1,030 kg urgent air-eligible subset)",
                "baseline_impact": (
                    "Unmitigated cancellation drops fulfillment to 47.27%, mean daily cost to $23,699.06, "
                    "CVaR95 to $88,527.36, and net gross margin to -12.26% (V2.5 `sailing_cancellation` audit)."
                ),
            },
            "options": [
                {
                    "option_id": "opt_hybrid_air_split_alt",
                    "label": "Hybrid Triage: Alt Ocean (B) + Split Cargo (E) + Selective Sea-to-Air (F) for VIP Only",
                    "label_zh": "方案组合：备选海运 (B) + 紧急拆票 (E) + VIP 轻量货定向海转空 (F)（推荐）",
                    "action_code": "B_E_F",
                    "recommended": True,
                    "estimated_cost_usd": 20834.57,
                    "cost_delta_vs_baseline_usd": -2864.49,
                    "incremental_surcharge_usd": 1150.0,
                    "transit_delta_days": -2,
                    "expected_fulfillment_pct": 86.50,
                    "expected_margin_pct": 1.30,
                    "cvar95_risk_usd": 77834.01,
                    "approval_level": "Operations Manager",
                    "pros": [
                        "Avoids wasted primary standby spend on cancelled sailings by shifting immediately to non-correlated alternate ocean (OCEAN-BETA) and split-lot triage.",
                        "Reserves expensive Sea-to-Air (5-day transit, 3% residual risk) strictly for high-penalty lightweight VIP cargo (< 450 kg/slot) with customer co-pay.",
                        "Matches or improves on the V2.5 static-heuristic cancellation benchmark ($20,834.57/day, CVaR95 $77,834.01, +1.30% margin).",
                    ],
                    "cons": [
                        "High operational coordination load: requires warehouse LCL split-packing, dual customs entries, and rapid air waybill (AWB) booking.",
                        "Sea-to-air surcharge can exceed the $1,200 daily internal remediation budget unless shipper signs surcharge addendum (V2.5 diagnostic noted single large air lot = $1,610.37 & 1,030 kg).",
                    ],
                },
                {
                    "option_id": "opt_split_alt_ocean_only",
                    "label": "Option E+B: Split Cargo & Reroute to Alternate Ocean (No Air)",
                    "label_zh": "方案 E+B：拆票分流 + 换乘备选海运（不走空运）",
                    "action_code": "E_B",
                    "recommended": False,
                    "estimated_cost_usd": 21297.76,
                    "cost_delta_vs_baseline_usd": -2401.30,
                    "incremental_surcharge_usd": 620.0,
                    "transit_delta_days": 3,
                    "expected_fulfillment_pct": 81.80,
                    "expected_margin_pct": -0.89,
                    "cvar95_risk_usd": 79752.07,
                    "approval_level": "Supervisor",
                    "pros": [
                        "Eliminates extreme air-freight cost exposure and stays closer to daily ocean budget.",
                        "Recovers 81.80% fulfillment (Policy D zero-booking CP-SAT benchmark in `policy_ablation_95a77d0.md`).",
                    ],
                    "cons": [
                        "Cannot rescue strict production-line VIP orders that need <= 7 day delivery.",
                        "Still yields slightly negative net margin (-0.89%) due to SLA penalties on urgent lots.",
                    ],
                },
                {
                    "option_id": "opt_defer_all_next_week",
                    "label": "Option D: Defer All Cargo to Next Weekly Sailing (+7d)",
                    "label_zh": "方案 D：全批顺延至下一周航次（+7天）",
                    "action_code": "D",
                    "recommended": False,
                    "estimated_cost_usd": 22389.87,
                    "cost_delta_vs_baseline_usd": -1309.19,
                    "incremental_surcharge_usd": 0.0,
                    "transit_delta_days": 7,
                    "expected_fulfillment_pct": 69.37,
                    "expected_margin_pct": -6.06,
                    "cvar95_risk_usd": 83025.59,
                    "approval_level": "Supervisor",
                    "pros": [
                        "Minimal warehouse rework—keeps LCL consolidation intact without stripping the container.",
                        "Zero air or spot surcharge.",
                    ],
                    "cons": [
                        "Severe SLA breach across First-Class and Same-Day/Priority shipments (+7 day delay).",
                        "Margin deteriorates to -6.06% with high customer escalation risk.",
                    ],
                },
                {
                    "option_id": "opt_standby_locked_reference",
                    "label": "Negative-Finding Ref: Pre-Booked Primary Standby Policy (V2.5 Locked alpha=0)",
                    "label_zh": "负面发现对照：V2.5 锁定 Standby 预留策略（取消日失效）",
                    "action_code": "STANDBY_REF",
                    "recommended": False,
                    "estimated_cost_usd": 20901.41,
                    "cost_delta_vs_baseline_usd": -2797.65,
                    "incremental_surcharge_usd": 192.0,
                    "transit_delta_days": 4,
                    "expected_fulfillment_pct": 85.16,
                    "expected_margin_pct": 0.99,
                    "cvar95_risk_usd": 78403.97,
                    "approval_level": "Operations Manager",
                    "pros": [
                        "Retains 85.16% fulfillment across the full 147-day horizon because standby still helps on non-cancelled days."
                    ],
                    "cons": [
                        "CRITICAL V2.5/V2.6 NEGATIVE FINDING: Pre-booked standby is tied to the primary sailing and becomes unusable on blank-sailing days while still charging $192/day.",
                        "Underperformed static heuristic on mean cost ($20,901.41 vs $20,834.57), CVaR95 ($78,403.97 vs $77,834.01), and net margin (+0.99% vs +1.30%).",
                        "Root cause confirmed in `cvar_weight_diagnostic_95a77d0.md`: 64/64 Stage-1 training scenarios had `cancelled=False`, so MILP could not hedge blank-sailing correlation.",
                    ],
                },
            ],
            "why_recommended": {
                "recommended_option_id": "opt_hybrid_air_split_alt",
                "recommended_option_label": "Hybrid Triage: Alt Ocean (B) + Split Cargo (E) + Selective Sea-to-Air (F) for VIP Only",
                "rationale_points": [
                    "Directly addresses the V2.5 structural weakness: when the primary vessel cancels, primary standby buffers fail; resilience requires non-correlated alternate carriers (OCEAN-BETA) plus selective cargo splitting.",
                    "Converts only lightweight, highest-penalty VIP sub-lots to air freight (protecting SLA without blowing the budget on heavy low-margin freight), while shifting bulk cargo to alternate ocean.",
                    "Requires explicit customer co-pay confirmation for Sea-to-Air and Manager sign-off before execution, turning solver math into a realistic freight-forwarding governance workflow.",
                ],
                "evidence_metrics": {
                    "audit_source": "docs/audit/cvar_isolation_95a77d0.md & cvar_weight_diagnostic_95a77d0.md (sailing_cancellation)",
                    "locked_standby_mean_cost_usd": 20901.41,
                    "static_heuristic_mean_cost_usd": 20834.57,
                    "locked_standby_cvar95_usd": 78403.97,
                    "static_heuristic_cvar95_usd": 77834.01,
                    "stage1_cancelled_scenarios_count": 0,
                    "stage1_total_scenarios_count": 64,
                },
            },
            "risks_borne": [
                "Structural standby limitation (preserved V2.5/V2.6 negative finding): Prepaid primary standby slots do NOT protect against primary blank sailings; cross-carrier standby or explicit blank-sailing scenarios in Stage-1 MILP are needed to hedge cancellation risk.",
                "Air weight & budget ceiling: In V2.5 parameters, heavy orders (~1,030 kg, $1,610.37 air surcharge) exceed both the 450 kg/slot air cap and $1,200/day remediation budget; Sea-to-Air is only feasible for split lightweight urgent parcels or customer-funded charters.",
                "Post-gate LCL friction: If the consolidated container already passed terminal gate-in, splitting urgent cargo requires customs cancellation/un-linking and CFS re-working, risking missed cut-off on the alternate vessel.",
            ],
            "human_approvals": [
                {
                    "approval_id": "APR-S3-01",
                    "role": "Operations Manager",
                    "decision_item": "Approve Sea-to-Air conversion (Action F) and any single-order remediation cost > $150 or budget exception.",
                    "threshold_or_trigger": "Action F (Sea-to-Air) or remediation cost > $150/order",
                    "why_human_required": "Air conversion multiplies freight cost 5x-10x and requires margin/budget waiver.",
                    "cannot_auto_execute": True,
                },
                {
                    "approval_id": "APR-S3-02",
                    "role": "Shipper / Customer Written Consent (via CS)",
                    "decision_item": "Sign written confirmation for Sea-to-Air surcharge co-pay or acceptance of +7d rollover.",
                    "threshold_or_trigger": "Any pass-through air freight surcharge or contractual ETA breach",
                    "why_human_required": "Freight forwarder cannot unilaterally bill air freight charges without shipper authorization.",
                    "cannot_auto_execute": True,
                },
                {
                    "approval_id": "APR-S3-03",
                    "role": "CFS Warehouse & Customs Supervisor",
                    "decision_item": "Approve container un-stuffing / short-ship split (Action E) and re-filing of Master/House manifests.",
                    "threshold_or_trigger": "LCL cargo split after warehouse stuffing or post-gate blank sailing",
                    "why_human_required": "Must prevent customs hold on remaining unaffected house bills inside the container.",
                    "cannot_auto_execute": True,
                },
            ],
        },
    ]


_SCENARIOS_CACHE: tuple[dict[str, Any], ...] = tuple(_build_demo_scenarios())
_SCENARIOS_BY_ID: dict[str, dict[str, Any]] = {
    item["scenario_id"]: item for item in _SCENARIOS_CACHE
}


def get_demo_scenarios() -> list[dict[str, Any]]:
    """Return all 3 structured one-click demo scenarios (deep-copy safe)."""
    return [copy.deepcopy(item) for item in _SCENARIOS_CACHE]


def get_demo_scenario(scenario_id: str) -> dict[str, Any] | None:
    """Lookup a single demo scenario by ID, or return None if not found."""
    found = _SCENARIOS_BY_ID.get(scenario_id)
    return copy.deepcopy(found) if found is not None else None
