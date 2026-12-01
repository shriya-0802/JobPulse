from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx

from app.config import HTTP_TIMEOUT_SECONDS, USER_AGENT

_SHEET_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9-_]+)")


@dataclass
class RawIngestedJob:
    company: str
    title: str
    domain: str
    location: str
    experience_label: str
    salary_text: str
    description: str
    apply_url: str
    posted_at: str | None = None
    external_id: str | None = None


def parse_google_sheet_url(raw_url: str) -> tuple[str, str]:
    m = _SHEET_ID_RE.search(raw_url)
    if not m:
        raise ValueError(f"Invalid Google Sheets URL: {raw_url}")
    sheet_id = m.group(1)
    parsed = urlparse(raw_url)
    gid = "0"
    for part in (parsed.query, parsed.fragment):
        qs = parse_qs(part)
        if qs.get("gid"):
            gid = qs["gid"][0]
            break
    return sheet_id, gid


def _parse_excel_or_text_date(raw: str) -> str | None:
    s = (raw or "").strip()
    if not s:
        return None
    try:
        num = float(s)
        if 35000 <= num <= 70000:
            dt = datetime(1899, 12, 30) + timedelta(days=int(num))
            return dt.strftime("%Y-%m-%d")
    except ValueError:
        pass

    normalized = s.replace("Sept", "Sep")
    for fmt in ("%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%b %d, %Y"):
        try:
            return datetime.strptime(normalized, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return s


def _col_index(col_letters: str) -> int:
    idx = 0
    for ch in col_letters:
        if ch.isalpha():
            idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx - 1


def parse_xlsx_bytes(data: bytes, fallback_url: str) -> tuple[list[RawIngestedJob], dict[str, str]]:
    ns_main = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rel_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            strings = ["".join(si.itertext()) for si in ss_root.findall("s:si", ns_main)]

        sheet_files = sorted(
            name for name in zf.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", name)
        )
        if not sheet_files:
            raise ValueError("No worksheet XML found inside XLSX export")

        sheet_path = sheet_files[0]
        rels_path = sheet_path.replace("xl/worksheets/", "xl/worksheets/_rels/") + ".rels"
        rels: dict[str, str] = {}
        if rels_path in zf.namelist():
            rels_root = ET.fromstring(zf.read(rels_path))
            for rel in rels_root:
                rid = rel.attrib.get("Id")
                target = rel.attrib.get("Target")
                if rid and target:
                    rels[rid] = target

        ws_root = ET.fromstring(zf.read(sheet_path))
        hyperlinks: dict[str, str] = {}
        for hl in ws_root.findall(".//s:hyperlink", ns_main):
            ref = hl.attrib.get("ref")
            rid = hl.attrib.get(rel_attr)
            if ref and rid and rid in rels:
                hyperlinks[ref] = rels[rid]

        parsed_rows: list[tuple[dict[int, str], dict[int, str]]] = []
        for row in ws_root.findall(".//s:row", ns_main):
            vals: dict[int, str] = {}
            links: dict[int, str] = {}
            for cell in row.findall("s:c", ns_main):
                ref = cell.attrib.get("r", "")
                col_letters = "".join(ch for ch in ref if ch.isalpha())
                if not col_letters:
                    continue
                c_idx = _col_index(col_letters)
                ctype = cell.attrib.get("t")
                v_el = cell.find("s:v", ns_main)
                is_el = cell.find("s:is", ns_main)
                val = ""
                if v_el is not None and v_el.text is not None:
                    if ctype == "s":
                        s_idx = int(v_el.text)
                        val = strings[s_idx] if 0 <= s_idx < len(strings) else v_el.text
                    else:
                        val = v_el.text
                elif is_el is not None:
                    val = "".join(is_el.itertext())
                vals[c_idx] = val.strip()
                if ref in hyperlinks:
                    links[c_idx] = hyperlinks[ref]
            if any(vals.values()):
                parsed_rows.append((vals, links))

    return _extract_jobs_from_grid(parsed_rows, fallback_url)


def parse_csv_bytes(data: bytes, fallback_url: str) -> tuple[list[RawIngestedJob], dict[str, str]]:
    text = data.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    parsed_rows: list[tuple[dict[int, str], dict[int, str]]] = []
    for row in reader:
        vals = {idx: cell.strip() for idx, cell in enumerate(row) if cell.strip()}
        if vals:
            parsed_rows.append((vals, {}))
    return _extract_jobs_from_grid(parsed_rows, fallback_url)


def _extract_jobs_from_grid(
    parsed_rows: list[tuple[dict[int, str], dict[int, str]]],
    fallback_url: str,
) -> tuple[list[RawIngestedJob], dict[str, str]]:
    banner_lines: list[str] = []
    header_idx: int | None = None
    col_map: dict[str, int] = {}

    for idx, (vals, _) in enumerate(parsed_rows[:25]):
        row_texts = {c: v.lower() for c, v in vals.items()}
        joined = " | ".join(vals.values())
        if any(k in row_texts.values() for k in ("company", "organization")) and any(
            k in row_texts.values() for k in ("role", "title", "position", "job title")
        ):
            header_idx = idx
            for c, label in row_texts.items():
                if label in ("company", "organization"):
                    col_map["company"] = c
                elif label in ("role", "title", "position", "job title"):
                    col_map["title"] = c
                elif label in ("domain", "category", "department"):
                    col_map["domain"] = c
                elif label in ("experience", "level", "experience level"):
                    col_map["experience"] = c
                elif label in ("apply", "link", "apply link", "url"):
                    col_map["apply"] = c
                elif label in ("added", "date", "posted", "posted date"):
                    col_map["added"] = c
                elif label in ("location", "city"):
                    col_map["location"] = c
                elif label in ("salary", "ctc", "package", "compensation", "stipend"):
                    col_map["salary"] = c
            break
        banner_lines.append(joined)

    if header_idx is None:
        # Assume standard 0..5 schema if no explicit header found
        header_idx = -1
        col_map = {"company": 0, "title": 1, "domain": 2, "experience": 3, "apply": 4, "added": 5}

    banner_text = " ".join(banner_lines)
    default_location = "Bengaluru, India" if re.search(r"\bbengaluru\b|\bbangalore\b", banner_text, re.I) else "India"

    jobs: list[RawIngestedJob] = []
    current_domain = ""

    for vals, links in parsed_rows[header_idx + 1 :]:
        company = vals.get(col_map.get("company", 0), "")
        title = vals.get(col_map.get("title", 1), "")

        # Skip section divider rows like "Software engineering · 1076 roles"
        if company and not title:
            if "·" in company and "role" in company.lower():
                current_domain = company.split("·")[0].strip()
            continue
        if not company or not title:
            continue
        if company.lower() == "company" and title.lower() in ("role", "title"):
            continue

        domain = vals.get(col_map.get("domain", 2), "") or current_domain
        exp_label = vals.get(col_map.get("experience", 3), "")
        apply_col = col_map.get("apply", 4)
        apply_cell = vals.get(apply_col, "")
        apply_url = links.get(apply_col, "")
        if not apply_url and apply_cell.startswith(("http://", "https://")):
            apply_url = apply_cell
        if not apply_url:
            # Fallback to any hyperlink on that row
            for url in links.values():
                if url.startswith(("http://", "https://")):
                    apply_url = url
                    break
        if not apply_url:
            apply_url = fallback_url

        added_raw = vals.get(col_map.get("added", 5), "")
        posted_at = _parse_excel_or_text_date(added_raw)
        location = vals.get(col_map.get("location", -1), "") or default_location
        salary_text = vals.get(col_map.get("salary", -1), "")

        jobs.append(
            RawIngestedJob(
                company=company,
                title=title,
                domain=domain,
                location=location,
                experience_label=exp_label,
                salary_text=salary_text,
                description="",
                apply_url=apply_url,
                posted_at=posted_at,
                external_id=apply_url,
            )
        )

    meta = {
        "banner": banner_text[:400],
        "default_location": default_location,
        "parsed_rows": str(len(jobs)),
    }
    return jobs, meta


async def fetch_google_sheet_jobs(
    raw_url: str,
    client: httpx.AsyncClient | None = None,
) -> tuple[list[RawIngestedJob], dict[str, str]]:
    sheet_id, gid = parse_google_sheet_url(raw_url)
    xlsx_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx&gid={gid}"
    csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"

    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(
            timeout=HTTP_TIMEOUT_SECONDS,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )
    try:
        resp = await client.get(xlsx_url)
        if resp.status_code == 200 and resp.content[:2] == b"PK":
            return parse_xlsx_bytes(resp.content, raw_url)

        csv_resp = await client.get(csv_url)
        csv_resp.raise_for_status()
        return parse_csv_bytes(csv_resp.content, raw_url)
    finally:
        if owns_client:
            await client.aclose()
