from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from bs4 import BeautifulSoup


@dataclass
class EligibilityResult:
    job_type: Literal["full_time", "internship"]
    min_yoe_required: float | None
    max_yoe_required: float | None
    fresher_eligible: bool
    fresher_reason: str
    location_eligible: bool
    location_reason: str
    domain_eligible: bool
    domain_reason: str


_SENIOR_TITLE_RE = re.compile(
    r"(?:\b(?:senior|sr\.?|staff|principal|lead|tech\s+lead|team\s+lead|intermediate|experienced|"
    r"manager|director|vp|vice\s+president|head\s+of|architect|chief|c-level|phd|doctorate|"
    r"distinguished|fellow|sde-?[234]|sde\s*(?:ii|iii|iv)|"
    r"level\s*[2345]|l[456]|"
    r"(?:engineer|developer|analyst|scientist|sdet)\s+(?:ii|iii|iv|2|3|4))\b)",
    re.IGNORECASE,
)

_INTERN_TITLE_RE = re.compile(
    r"\b(?:intern|internship|co-op|summer\s+analyst|winter\s+intern|apprentice)\b",
    re.IGNORECASE,
)

_FRESHER_POSITIVE_RE = re.compile(
    r"\b(?:fresher|fresh\s+graduate|new\s+grad|university\s+grad|campus\s+hire|"
    r"entry\s*[- ]?level|graduate\s+engineer|trainee|2026\s+batch|2025/2026|"
    r"0\s*(?:-|to|\u2013)\s*[12]\s*(?:years?|yrs?)|no\s+(?:prior\s+)?(?:full[- ]time\s+)?experience)\b",
    re.IGNORECASE,
)

_YOE_RANGE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:-|to|\u2013|\u2014)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
    re.IGNORECASE,
)

_YOE_PLUS_RE = re.compile(
    r"(?:minimum(?:\s+of)?|min\.?|at\s+least|require[sd]?|with|having)?\s*"
    r"(\d+(?:\.\d+)?)\s*\+\s*(?:years?|yrs?)",
    re.IGNORECASE,
)

_YOE_EXPLICIT_RE = re.compile(
    r"(?:minimum(?:\s+of)?|at\s+least|min\.?|require[sd]?)\s+"
    r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp|work|industry|software|engineering|development|hands-on)?",
    re.IGNORECASE,
)

_YOE_OF_EXP_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:years?|yrs?)\s+(?:of\s+)?(?:relevant\s+|professional\s+|industry\s+|full[- ]time\s+|hands[- ]on\s+|software\s+|data\s+)?experience",
    re.IGNORECASE,
)

_NON_JOB_AGE_CONTEXT_RE = re.compile(
    r"(?:in\s+business|founded|history|in\s+the\s+market|serving|b\.?tech|bachelor|"
    r"degree|undergraduate|university|college|over\s+\d+\s+years\s+of\s+(?:building|helping|delivering|innovation)|"
    r"internship|stipend|bond|service\s+agreement)",
    re.IGNORECASE,
)

_INDIA_OR_GLOBAL_LOC_RE = re.compile(
    r"\b(?:bengaluru|bangalore|blr|karnataka|india|hyderabad|pune|chennai|"
    r"mumbai|delhi|ncr|noida|gurugram|gurgaon|pan\s+india|apac|worldwide|anywhere|global)\b",
    re.IGNORECASE,
)

_REMOTE_RE = re.compile(r"\b(?:remote|work\s+from\s+home|wfh|distributed)\b", re.IGNORECASE)

_NON_INDIA_RESTRICTED_RE = re.compile(
    r"\b(?:u\.?s\.?\s*only|united\s+states\s*only|usa\s*only|north\s+america\s*only|"
    r"u\.?s\.?\s*[-/]\s*remote|remote\s*[-\u2013\u2014]\s*(?:u\.?s\.?a?|united\s+states|canada|uk|eu|emea|latam|americas|houston)|"
    r"(?:americas|latam|canada|usa|europe|emea|germany)\s*(?:,\s*(?:americas|latam|canada|usa|europe|emea|germany|timezones))*\s*timezones|"
    r"europe\s*only|eu\s*only|uk\s*only|canada\s*only|emea\s*only|latam\s*only|"
    r"must\s+(?:be\s+)?(?:located|reside|authorized\s+to\s+work)\s+in\s+(?:the\s+)?(?:us|usa|united\s+states|uk|canada|eu))\b",
    re.IGNORECASE,
)

_US_STATE_REMOTE_RE = re.compile(
    r"\bRemote\s*[-\u2013\u2014]\s*(?:AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)\b"
)

_FOREIGN_ONSITE_CITY_RE = re.compile(
    r"\b(?:san\s+francisco|new\s+york|seattle|austin|boston|los\s+angeles|chicago|denver|"
    r"usa|united\s+states|london|paris|berlin|munich|hamburg|frankfurt|amsterdam|dublin|toronto|vancouver|"
    r"singapore|tokyo|sydney|melbourne|mexico\s+city|são\s+paulo|sao\s+paulo|madrid|zurich|europe|emea|germany|switzerland|austria)\b",
    re.IGNORECASE,
)

_EXCLUDED_SHEET_DOMAINS = {
    "sales & marketing",
    "hr & talent",
    "finance & accounting",
    "risk & compliance",
}

_EXCLUDED_ROLE_KEYWORDS_RE = re.compile(
    r"\b(?:account\s+executive|account\s+development|business\s+development|sales\s+(?:development|operations|rep|contractor)|"
    r"inside\s+sales|talent\s+acquisition|recruiter|human\s+resources|\bhr\b|payroll|accountant|"
    r"financial\s+analyst|chartered\s+accountant|tax\s+|legal\s+|counsel\b|attorney\b|compliance\s+officer|"
    r"employer\s+branding|community\s+manager|content\s+(?:writer|reviewer|creator)|freelance\s+writer|copywriter|"
    r"bilingual\s+evaluator|domain\s+researcher|ai\s+trainer|data\s+annotator|"
    r"product\s+designer|ux\s+designer|ui/ux\s+designer|graphic\s+designer|brand\s+designer|"
    r"physical\s+design|rtl\s+design|vlsi|asic\s+|pcb\s+|supplier\s+development|"
    r"mechanical\s+engineer|electrical\s+engineer|civil\s+engineer|procurement|"
    r"customer\s+(?:success|service)\s+(?:manager|representative)|patient\s+care|service\s+desk|executive\s+assistant|office\s+manager|office\s+assistant)\b",
    re.IGNORECASE,
)


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    if "<" in raw and ">" in raw:
        soup = BeautifulSoup(raw, "html.parser")
        return re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    return re.sub(r"\s+", " ", raw).strip()


def extract_yoe_bounds(title: str, description_text: str) -> tuple[float | None, float | None, str]:
    # Check title first — title overrides like "(3-5 years)" are definitive!
    title_clean = title or ""
    for m in _YOE_RANGE_RE.finditer(title_clean):
        lo, hi = float(m.group(1)), float(m.group(2))
        if 0 <= lo <= hi <= 25:
            return lo, hi, f"Title specifies {lo:g}-{hi:g} years"
    for m in _YOE_PLUS_RE.finditer(title_clean):
        lo = float(m.group(1))
        if 0 <= lo <= 25:
            return lo, None, f"Title specifies {lo:g}+ years"

    desc = description_text or ""
    candidates: list[tuple[float, float | None, str]] = []

    for m in _YOE_RANGE_RE.finditer(desc):
        lo, hi = float(m.group(1)), float(m.group(2))
        if not (0 <= lo <= hi <= 20):
            continue
        ctx = desc[max(0, m.start() - 50) : min(len(desc), m.end() + 50)]
        if _NON_JOB_AGE_CONTEXT_RE.search(ctx):
            continue
        candidates.append((lo, hi, f"JD specifies {lo:g}-{hi:g} years experience"))

    for pat in (_YOE_EXPLICIT_RE, _YOE_OF_EXP_RE, _YOE_PLUS_RE):
        for m in pat.finditer(desc):
            lo = float(m.group(1))
            if not (0 <= lo <= 20):
                continue
            ctx = desc[max(0, m.start() - 60) : min(len(desc), m.end() + 60)]
            if _NON_JOB_AGE_CONTEXT_RE.search(ctx):
                continue
            # Require at least one job/experience word nearby for bare `N+ years`
            if pat is _YOE_PLUS_RE and not re.search(
                r"\b(?:experience|exp|work|software|engineering|developer|industry|hands-on|required|minimum|prefer|python|java|sql|data|cloud)\b",
                ctx,
                re.IGNORECASE,
            ):
                continue
            candidates.append((lo, None, f"JD specifies {lo:g}+ years experience"))

    if candidates:
        # Take the smallest explicit requirement first if 0-1 vs 5+ preferred, OR wait:
        # If JD says "0-2 years", min is 0. If JD says "2+ years required", min is 2.
        # Sort by min_yoe ascending so "0-2 years" isn't shadowed by "2 years preferred".
        candidates.sort(key=lambda c: c[0])
        lo, hi, reason = candidates[0]
        return lo, hi, reason

    return None, None, ""


def evaluate_eligibility(
    title: str,
    description: str,
    location: str = "",
    domain: str = "",
    experience_label: str = "",
    require_fresher_0_yoe: bool = True,
    allow_internships: bool = True,
    require_india_or_remote: bool = True,
) -> EligibilityResult:
    desc_text = strip_html(description)
    title_l = (title or "").strip().lower()
    exp_l = (experience_label or "").strip().lower()
    dom_l = (domain or "").strip().lower()
    loc_text = (location or "").strip()

    is_intern = bool(_INTERN_TITLE_RE.search(title_l)) or exp_l == "internship"
    job_type: Literal["full_time", "internship"] = "internship" if is_intern else "full_time"

    min_yoe, max_yoe, yoe_reason = extract_yoe_bounds(title, desc_text)

    # 1. Fresher / 0 YOE Eligibility
    fresher_eligible = True
    fresher_reason = "Entry-level / Fresher compatible"

    if is_intern and not allow_internships:
        fresher_eligible = False
        fresher_reason = "Internship excluded by current filter policy"
    elif _SENIOR_TITLE_RE.search(title or ""):
        fresher_eligible = False
        fresher_reason = "Senior/Mid-level title marker rejected for fresher profile"
    elif exp_l in {"senior", "lead", "mid level", "principal", "director", "vp", "c-level"} and not (
        is_intern or _FRESHER_POSITIVE_RE.search(title or "")
    ):
        fresher_eligible = False
        fresher_reason = f"Experience tier '{experience_label}' requires prior full-time experience"
    elif require_fresher_0_yoe and min_yoe is not None and min_yoe >= 1.0:
        fresher_eligible = False
        fresher_reason = f"Ineligible (0 YOE fresher): {yoe_reason}"
    elif min_yoe == 0.0:
        fresher_eligible = True
        fresher_reason = f"Eligible: {yoe_reason}"
    elif is_intern:
        fresher_eligible = True
        fresher_reason = "Eligible: Internship role (2 prior internships)"
    elif _FRESHER_POSITIVE_RE.search(f"{title} {desc_text}"):
        fresher_eligible = True
        fresher_reason = "Eligible: Explicitly fresher / New Grad / Entry-level friendly"
    elif exp_l in {"entry level", "internships & freshers"}:
        fresher_eligible = True
        fresher_reason = "Eligible: Entry-level role with no higher YOE requirement found"
    elif exp_l in {"not specified", ""}:
        # If no YOE requirement and no senior title, evaluate conservatively:
        # If description explicitly exists and has no >=1 yr requirement, mark eligible;
        # If no description at all (bare sheet row with 'Not specified'), mark ineligible unless title has L1/Jr/Associate/Grad/SWE-1/Software Engineer!
        if desc_text:
            fresher_eligible = True
            fresher_reason = "Eligible: JD has no >=1 yr full-time experience barrier"
        elif re.search(
            r"\b(?:new\s+grad|fresher|junior|jr\.?|associate|trainee|graduate|"
            r"level\s*1|l1|sde[- ]?1|sdet[- ]?1|engineer\s*1|engineer\s*i\b)\b",
            title_l,
        ):
            fresher_eligible = True
            fresher_reason = "Eligible: Entry-level title indicator"
        else:
            fresher_eligible = False
            fresher_reason = "Experience unspecified without entry-level indicator or JD verification"

    # 2. Location Eligibility
    location_eligible = True
    location_reason = "Location matches Bengaluru / India / Remote"
    if require_india_or_remote:
        combined_loc = f"{loc_text} {title}".strip()
        if not combined_loc:
            location_eligible = True
            location_reason = "Location unspecified (review manually)"
        elif _US_STATE_REMOTE_RE.search(combined_loc) or _NON_INDIA_RESTRICTED_RE.search(f"{combined_loc} {desc_text[:600]}"):
            location_eligible = False
            location_reason = f"Location restricted outside India: {loc_text}"
        elif _INDIA_OR_GLOBAL_LOC_RE.search(combined_loc) and not _NON_INDIA_RESTRICTED_RE.search(combined_loc):
            location_eligible = True
            location_reason = f"India/Global location match: {loc_text}"
        elif _REMOTE_RE.search(combined_loc) and not _FOREIGN_ONSITE_CITY_RE.search(loc_text):
            location_eligible = True
            location_reason = f"Remote role without non-India restriction: {loc_text}"
        elif _FOREIGN_ONSITE_CITY_RE.search(loc_text):
            location_eligible = False
            location_reason = f"Non-India onsite location: {loc_text}"
        else:
            location_eligible = False
            location_reason = f"Location outside India/Remote criteria: {loc_text}"

    # 3. Domain Relevance
    domain_eligible = True
    domain_reason = "Aligned with CSE Software / AI / Data / Cloud profile"
    if dom_l in _EXCLUDED_SHEET_DOMAINS:
        domain_eligible = False
        domain_reason = f"Non-engineering sheet domain: {domain}"
    elif _EXCLUDED_ROLE_KEYWORDS_RE.search(title or ""):
        domain_eligible = False
        domain_reason = f"Non-software/non-CSE role category: {title}"

    return EligibilityResult(
        job_type=job_type,
        min_yoe_required=min_yoe,
        max_yoe_required=max_yoe,
        fresher_eligible=fresher_eligible,
        fresher_reason=fresher_reason,
        location_eligible=location_eligible,
        location_reason=location_reason,
        domain_eligible=domain_eligible,
        domain_reason=domain_reason,
    )
