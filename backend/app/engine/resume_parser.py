from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

from app.engine.matcher import extract_skills


def parse_resume_pdf(pdf_path: Path) -> dict[str, object]:
    reader = PdfReader(str(pdf_path))
    pages_text = [page.extract_text() or "" for page in reader.pages]
    full_text = "\n".join(pages_text)

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", full_text)
    phone_match = re.search(r"(?:\+91[-\s]?)?\d{10}|\+\d{1,3}[-\s]\d{6,12}", full_text)
    linkedin_match = re.search(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9_-]+", full_text, re.IGNORECASE)
    github_match = re.search(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_-]+", full_text, re.IGNORECASE)
    cgpa_match = re.search(r"CGPA\s*[:\-]?\s*(\d+(?:\.\d+)?(?:\s*/\s*10)?)", full_text, re.IGNORECASE)

    skills = extract_skills(full_text)
    lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
    guessed_name = lines[0].title() if lines and len(lines[0].split()) <= 4 else None

    result: dict[str, object] = {
        "raw_text_length": len(full_text),
        "skills": skills,
    }
    if guessed_name:
        result["full_name"] = guessed_name
    if email_match:
        result["email"] = email_match.group(0)
    if phone_match:
        result["phone"] = phone_match.group(0)
    if linkedin_match:
        url = linkedin_match.group(0)
        result["linkedin_url"] = url if url.startswith("http") else f"https://{url}"
    if github_match:
        url = github_match.group(0)
        result["github_url"] = url if url.startswith("http") else f"https://{url}"
    if cgpa_match:
        result["cgpa"] = cgpa_match.group(1).replace(" ", "")
    return result
