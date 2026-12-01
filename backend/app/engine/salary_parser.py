from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.config import CURRENCY_TO_INR

PackageStatus = Literal[
    "verified_gt_min",
    "range_overlaps_min",
    "below_or_equal_min",
    "undisclosed",
]


@dataclass
class SalaryParseResult:
    raw: str
    currency: str
    min_lpa: float | None
    max_lpa: float | None
    status: PackageStatus
    note: str


_US_CONTEXT_RE = re.compile(
    r"\b(?:in\s+the\s+u\.?s\.?a?|united\s+states|u\.?s\.?\s+base\s+salary|"
    r"san\s+francisco|new\s+york|seattle|austin|boston|california|washington|colorado|"
    r"zone\s+[a-c]|pay\s+transparency)\b",
    re.IGNORECASE,
)

_LPA_RANGE_RE = re.compile(
    r"(?:₹|rs\.?|inr|ctc)?\s*(\d{1,3}(?:\.\d{1,2})?)\s*(?:lpa|l\b|lakhs?)?\s*"
    r"(?:-|to|\u2013|\u2014)\s*(\d{1,3}(?:\.\d{1,2})?)\s*(?:lpa|lakhs?(?:\s*per\s*annum|\s*p\.?a\.?)?|l\b)",
    re.IGNORECASE,
)

_LPA_SINGLE_RE = re.compile(
    r"(?:ctc|package|salary|compensation|pay|up\s*to|upto|min(?:imum)?|from)?\s*[:\-]?\s*"
    r"(?:₹|rs\.?|inr)?\s*(\d{1,3}(?:\.\d{1,2})?)\s*\+?\s*"
    r"(?:lpa|lakhs?\s*(?:per\s*annum|p\.?a\.?|/\s*yr|/\s*year)?)",
    re.IGNORECASE,
)

_INR_ANNUAL_RANGE_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*(\d[\d,]{4,10}(?:\.\d{1,2})?)\s*(?:-|to|\u2013|\u2014)\s*"
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]{4,10}(?:\.\d{1,2})?)\s*"
    r"(?:/\s*(?:yr|year|annum)|per\s+(?:year|annum)|p\.?a\.?|annual(?:ly)?)?",
    re.IGNORECASE,
)

_INR_ANNUAL_SINGLE_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*(\d[\d,]{4,10}(?:\.\d{1,2})?)\s*"
    r"(?:/\s*(?:yr|year|annum)|per\s+(?:year|annum)|p\.?a\.?|annual(?:ly)?)",
    re.IGNORECASE,
)

_INR_MONTHLY_RANGE_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*(\d[\d,]{1,7}(?:\.\d+)?)\s*([kK])?\s*(?:-|to|\u2013|\u2014)\s*"
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]{1,7}(?:\.\d+)?)\s*([kK])?\s*"
    r"(?:/\s*(?:mo|month)|per\s*month|p\.?m\.?|monthly)",
    re.IGNORECASE,
)

_INR_MONTHLY_SINGLE_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*(\d[\d,]{1,7}(?:\.\d+)?)\s*([kK])?\s*"
    r"(?:/\s*(?:mo|month)|per\s*month|p\.?m\.?|monthly)",
    re.IGNORECASE,
)

_FX_MONTHLY_RANGE_RE = re.compile(
    r"(\$|USD\s*|€|EUR\s*|£|GBP\s*|SGD\s*)\s*(\d[\d,]*(?:\.\d+)?)\s*([kK])?\s*"
    r"(?:-|to|\u2013|\u2014)\s*(?:\$|USD\s*|€|EUR\s*|£|GBP\s*|SGD\s*)?\s*"
    r"(\d[\d,]*(?:\.\d+)?)\s*([kK])?\s*(?:/\s*(?:mo|month)|per\s*month|p\.?m\.?|monthly)",
    re.IGNORECASE,
)

_FX_MONTHLY_SINGLE_RE = re.compile(
    r"(\$|USD\s*|€|EUR\s*|£|GBP\s*|SGD\s*)\s*(\d[\d,]*(?:\.\d+)?)\s*([kK])?\s*"
    r"(?:/\s*(?:mo|month)|per\s*month|p\.?m\.?|monthly)",
    re.IGNORECASE,
)

_FX_HOURLY_RANGE_RE = re.compile(
    r"(\$|USD\s*|€|EUR\s*|£|GBP\s*|SGD\s*)\s*(\d+(?:\.\d+)?)\s*"
    r"(?:-|to|\u2013|\u2014)\s*(?:\$|USD\s*|€|EUR\s*|£|GBP\s*|SGD\s*)?\s*"
    r"(\d+(?:\.\d+)?)\s*(?:/\s*(?:hr|hour)|per\s*hour|hourly)",
    re.IGNORECASE,
)

_FX_RANGE_RE = re.compile(
    r"(\$|USD\s*|€|EUR\s*|£|GBP\s*|SGD\s*)\s*(\d[\d,]{1,8}(?:\.\d+)?)\s*([kK])?\s*"
    r"(?:-|to|\u2013|\u2014)\s*(?:\$|USD\s*|€|EUR\s*|£|GBP\s*|SGD\s*)?\s*"
    r"(\d[\d,]{1,8}(?:\.\d+)?)\s*([kK])?"
    r"(?!\s*(?:million|billion|[MB]\b))",
    re.IGNORECASE,
)

_FX_SINGLE_RE = re.compile(
    r"(?:salary|compensation|pay|stipend|package|ctc|base|annual)\s*[:\-]?\s*"
    r"(\$|USD\s*|€|EUR\s*|£|GBP\s*|SGD\s*)\s*(\d[\d,]{1,8}(?:\.\d+)?)\s*([kK])?"
    r"(?!\s*(?:million|billion|[MB]\b))",
    re.IGNORECASE,
)


def _to_num(num_str: str, k_suffix: str | None = None) -> float:
    val = float(num_str.replace(",", ""))
    if k_suffix and k_suffix.lower() == "k":
        val *= 1000.0
    return val


def _currency_code(prefix: str) -> str:
    p = prefix.strip().upper()
    if p in ("$", "USD"):
        return "USD"
    if p in ("€", "EUR"):
        return "EUR"
    if p in ("£", "GBP"):
        return "GBP"
    if p == "SGD":
        return "SGD"
    return "INR"


def evaluate_package_status(
    min_lpa: float | None,
    max_lpa: float | None,
    threshold_lpa: float = 8.0,
    strict_greater_than: bool = True,
) -> PackageStatus:
    if min_lpa is None and max_lpa is None:
        return "undisclosed"
    lo = min_lpa if min_lpa is not None else max_lpa
    hi = max_lpa if max_lpa is not None else min_lpa
    assert lo is not None and hi is not None

    if strict_greater_than:
        if lo > threshold_lpa:
            return "verified_gt_min"
        if hi > threshold_lpa:
            return "range_overlaps_min"
        return "below_or_equal_min"

    if lo >= threshold_lpa:
        return "verified_gt_min"
    if hi >= threshold_lpa:
        return "range_overlaps_min"
    return "below_or_equal_min"


def parse_salary(
    text: str,
    location: str = "",
    threshold_lpa: float = 8.0,
    strict_greater_than: bool = True,
) -> SalaryParseResult:
    if not text or not text.strip():
        return SalaryParseResult("", "", None, None, "undisclosed", "No compensation text provided")

    clean = re.sub(r"\s+", " ", text)
    loc_lower = (location or "").lower()
    is_india_job = any(
        tok in loc_lower
        for tok in ("india", "bengaluru", "bangalore", "hyderabad", "pune", "chennai", "mumbai", "delhi", "noida", "gurugram", "gurgaon")
    )

    # 1. Explicit INR LPA range (e.g. "8.5 - 14 LPA", "10 to 15 Lakhs per annum")
    for m in _LPA_RANGE_RE.finditer(clean):
        lo, hi = float(m.group(1)), float(m.group(2))
        if 0.5 <= lo <= hi <= 250.0:
            status = evaluate_package_status(lo, hi, threshold_lpa, strict_greater_than)
            return SalaryParseResult(
                raw=m.group(0).strip(),
                currency="INR",
                min_lpa=round(lo, 2),
                max_lpa=round(hi, 2),
                status=status,
                note=f"Parsed INR LPA range: {lo:g} - {hi:g} LPA",
            )

    # 2. Explicit single INR LPA (e.g. "12 LPA", "8.5 Lakhs per annum")
    for m in _LPA_SINGLE_RE.finditer(clean):
        val = float(m.group(1))
        if 0.5 <= val <= 250.0:
            status = evaluate_package_status(val, val, threshold_lpa, strict_greater_than)
            note = f"Parsed INR LPA: {val:g} LPA"
            if val == threshold_lpa and strict_greater_than:
                note = f"{val:g} LPA equals {threshold_lpa:g} LPA boundary (filter requires strictly > {threshold_lpa:g} LPA)"
            return SalaryParseResult(
                raw=m.group(0).strip(),
                currency="INR",
                min_lpa=round(val, 2),
                max_lpa=round(val, 2),
                status=status,
                note=note,
            )

    # 3. Monthly INR range (e.g. "₹75,000 - ₹90,000 / month")
    for m in _INR_MONTHLY_RANGE_RE.finditer(clean):
        lo_m = _to_num(m.group(1), m.group(2))
        hi_m = _to_num(m.group(3), m.group(4))
        if 5_000 <= lo_m <= hi_m <= 2_500_000:
            lo_lpa = round((lo_m * 12.0) / 100_000.0, 2)
            hi_lpa = round((hi_m * 12.0) / 100_000.0, 2)
            status = evaluate_package_status(lo_lpa, hi_lpa, threshold_lpa, strict_greater_than)
            return SalaryParseResult(
                raw=m.group(0).strip(),
                currency="INR",
                min_lpa=lo_lpa,
                max_lpa=hi_lpa,
                status=status,
                note=f"Annualized from monthly INR ({lo_lpa:g} - {hi_lpa:g} LPA)",
            )

    # 4. Single monthly INR (e.g. "₹80,000/month")
    for m in _INR_MONTHLY_SINGLE_RE.finditer(clean):
        val_m = _to_num(m.group(1), m.group(2))
        if 5_000 <= val_m <= 2_500_000:
            lpa = round((val_m * 12.0) / 100_000.0, 2)
            status = evaluate_package_status(lpa, lpa, threshold_lpa, strict_greater_than)
            return SalaryParseResult(
                raw=m.group(0).strip(),
                currency="INR",
                min_lpa=lpa,
                max_lpa=lpa,
                status=status,
                note=f"Annualized from monthly INR ({lpa:g} LPA)",
            )

    # 5. Annual INR range (e.g. "₹10,00,000 - ₹15,00,000")
    for m in _INR_ANNUAL_RANGE_RE.finditer(clean):
        lo_inr = _to_num(m.group(1))
        hi_inr = _to_num(m.group(2))
        if 100_000 <= lo_inr <= hi_inr <= 50_000_000:
            lo_lpa = round(lo_inr / 100_000.0, 2)
            hi_lpa = round(hi_inr / 100_000.0, 2)
            status = evaluate_package_status(lo_lpa, hi_lpa, threshold_lpa, strict_greater_than)
            return SalaryParseResult(
                raw=m.group(0).strip(),
                currency="INR",
                min_lpa=lo_lpa,
                max_lpa=hi_lpa,
                status=status,
                note=f"Parsed annual INR ({lo_lpa:g} - {hi_lpa:g} LPA)",
            )

    # 6. Single annual INR (e.g. "INR 12,00,000 / annum")
    for m in _INR_ANNUAL_SINGLE_RE.finditer(clean):
        val_inr = _to_num(m.group(1))
        if 100_000 <= val_inr <= 50_000_000:
            lpa = round(val_inr / 100_000.0, 2)
            status = evaluate_package_status(lpa, lpa, threshold_lpa, strict_greater_than)
            return SalaryParseResult(
                raw=m.group(0).strip(),
                currency="INR",
                min_lpa=lpa,
                max_lpa=lpa,
                status=status,
                note=f"Parsed annual INR ({lpa:g} LPA)",
            )

    # 7. Foreign currency monthly / hourly (e.g. "$3.5k-$5k/month", "$80 - $120/hr")
    for m in _FX_MONTHLY_RANGE_RE.finditer(clean):
        curr = _currency_code(m.group(1))
        lo = _to_num(m.group(2), m.group(3))
        hi = _to_num(m.group(4), m.group(5))
        if 400 <= lo <= hi <= 100_000:
            ctx = clean[max(0, m.start() - 140) : min(len(clean), m.end() + 80)]
            if not (is_india_job and curr == "USD" and _US_CONTEXT_RE.search(ctx)):
                rate = CURRENCY_TO_INR.get(curr, 84.5)
                lo_lpa = round((lo * 12.0 * rate) / 100_000.0, 2)
                hi_lpa = round((hi * 12.0 * rate) / 100_000.0, 2)
                status = evaluate_package_status(lo_lpa, hi_lpa, threshold_lpa, strict_greater_than)
                return SalaryParseResult(
                    raw=m.group(0).strip(),
                    currency=curr,
                    min_lpa=lo_lpa,
                    max_lpa=hi_lpa,
                    status=status,
                    note=f"Annualized from monthly {curr} @ {rate:g} ({lo_lpa:g} - {hi_lpa:g} LPA)",
                )

    for m in _FX_MONTHLY_SINGLE_RE.finditer(clean):
        curr = _currency_code(m.group(1))
        val = _to_num(m.group(2), m.group(3))
        if 400 <= val <= 100_000:
            ctx = clean[max(0, m.start() - 140) : min(len(clean), m.end() + 80)]
            if not (is_india_job and curr == "USD" and _US_CONTEXT_RE.search(ctx)):
                rate = CURRENCY_TO_INR.get(curr, 84.5)
                lpa = round((val * 12.0 * rate) / 100_000.0, 2)
                status = evaluate_package_status(lpa, lpa, threshold_lpa, strict_greater_than)
                return SalaryParseResult(
                    raw=m.group(0).strip(),
                    currency=curr,
                    min_lpa=lpa,
                    max_lpa=lpa,
                    status=status,
                    note=f"Annualized from monthly {curr} @ {rate:g} ({lpa:g} LPA)",
                )

    for m in _FX_HOURLY_RANGE_RE.finditer(clean):
        curr = _currency_code(m.group(1))
        lo, hi = float(m.group(2)), float(m.group(3))
        if 5.0 <= lo <= hi <= 500.0:
            ctx = clean[max(0, m.start() - 140) : min(len(clean), m.end() + 80)]
            if not (is_india_job and curr == "USD" and _US_CONTEXT_RE.search(ctx)):
                rate = CURRENCY_TO_INR.get(curr, 84.5)
                lo_lpa = round((lo * 1920.0 * rate) / 100_000.0, 2)
                hi_lpa = round((hi * 1920.0 * rate) / 100_000.0, 2)
                status = evaluate_package_status(lo_lpa, hi_lpa, threshold_lpa, strict_greater_than)
                return SalaryParseResult(
                    raw=m.group(0).strip(),
                    currency=curr,
                    min_lpa=lo_lpa,
                    max_lpa=hi_lpa,
                    status=status,
                    note=f"Annualized from hourly {curr} @ 1920h/yr ({lo_lpa:g} - {hi_lpa:g} LPA)",
                )

    # 8. Foreign currency annual ranges (USD / EUR / GBP / SGD)
    for m in _FX_RANGE_RE.finditer(clean):
        curr = _currency_code(m.group(1))
        lo = _to_num(m.group(2), m.group(3))
        hi = _to_num(m.group(4), m.group(5))
        if lo <= 500 and m.group(3) is None and m.group(5) is None:
            # Handle "$120-150k" where first lacked k but second had k? Skip if ambiguous tiny numbers like "$5-$10"
            continue
        if not (5_000 <= lo <= hi <= 1_000_000):
            continue
        ctx = clean[max(0, m.start() - 140) : min(len(clean), m.end() + 80)]
        if is_india_job and curr == "USD" and _US_CONTEXT_RE.search(ctx):
            return SalaryParseResult(
                raw=m.group(0).strip(),
                currency=curr,
                min_lpa=None,
                max_lpa=None,
                status="undisclosed",
                note="US pay-transparency range in JD; India CTC undisclosed",
            )
        rate = CURRENCY_TO_INR.get(curr, 84.5)
        lo_lpa = round((lo * rate) / 100_000.0, 2)
        hi_lpa = round((hi * rate) / 100_000.0, 2)
        status = evaluate_package_status(lo_lpa, hi_lpa, threshold_lpa, strict_greater_than)
        return SalaryParseResult(
            raw=m.group(0).strip(),
            currency=curr,
            min_lpa=lo_lpa,
            max_lpa=hi_lpa,
            status=status,
            note=f"Converted from {curr} @ {rate:g} INR/{curr} ({lo_lpa:g} - {hi_lpa:g} LPA)",
        )

    for m in _FX_SINGLE_RE.finditer(clean):
        curr = _currency_code(m.group(1))
        val = _to_num(m.group(2), m.group(3))
        if not (5_000 <= val <= 1_000_000):
            continue
        ctx = clean[max(0, m.start() - 140) : min(len(clean), m.end() + 80)]
        if is_india_job and curr == "USD" and _US_CONTEXT_RE.search(ctx):
            return SalaryParseResult(
                raw=m.group(0).strip(),
                currency=curr,
                min_lpa=None,
                max_lpa=None,
                status="undisclosed",
                note="US pay-transparency range in JD; India CTC undisclosed",
            )
        rate = CURRENCY_TO_INR.get(curr, 84.5)
        lpa = round((val * rate) / 100_000.0, 2)
        status = evaluate_package_status(lpa, lpa, threshold_lpa, strict_greater_than)
        return SalaryParseResult(
            raw=m.group(0).strip(),
            currency=curr,
            min_lpa=lpa,
            max_lpa=lpa,
            status=status,
            note=f"Converted from {curr} @ {rate:g} INR/{curr} ({lpa:g} LPA)",
        )

    return SalaryParseResult("", "", None, None, "undisclosed", "CTC undisclosed in posting")
