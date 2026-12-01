from __future__ import annotations

import re
from dataclasses import dataclass

from app.engine.eligibility import strip_html
from app.models import CandidateProfile

# Canonical skill -> regex patterns
SKILL_CANONICAL_PATTERNS: dict[str, str] = {
    "Java": r"\bjava\b(?!\s*script)",
    "Spring Boot": r"\bspring\s*boot\b|\bspring\s+framework\b",
    "Python": r"\bpython\b",
    "JavaScript": r"\bjavascript\b|\bjs\b",
    "TypeScript": r"\btypescript\b|\bts\b",
    "SQL": r"\bsql\b(?!\s*injection)",
    "C++": r"\bc\+\+\b|\bcpp\b",
    "React.js": r"\breact(?:\.js|js)?\b(?!\s*native)",
    "Next.js": r"\bnext(?:\.js|js)\b",
    "React Native": r"\breact\s+native\b",
    "Node.js": r"\bnode(?:\.js|js)\b",
    "Express.js": r"\bexpress(?:\.js|js)?\b",
    "FastAPI": r"\bfastapi\b",
    "Flask": r"\bflask\b",
    "REST APIs": r"\brest(?:ful)?\s*apis?\b",
    "Microservices": r"\bmicroservices?\b",
    "LLM / GenAI": r"\b(?:llm|llms|large\s+language\s+models?|generative\s+ai|genai|gemini|groq|openai)\b",
    "Prompt Design": r"\bprompt\s+(?:design|engineering)\b",
    "RAG": r"\brag\b|\bretrieval[- ]augmented\s+generation\b",
    "LangChain": r"\blangchain\b",
    "NLP": r"\bnlp\b|\bnatural\s+language\s+processing\b",
    "TensorFlow": r"\btensorflow\b",
    "Keras": r"\bkeras\b",
    "MySQL": r"\bmysql\b",
    "PostgreSQL": r"\bpostgres(?:ql)?\b",
    "MongoDB": r"\bmongodb\b|\bnosql\b",
    "Redis": r"\bredis\b",
    "Power BI": r"\bpower\s*bi\b",
    "AWS": r"\b(?:aws|amazon\s+web\s+services|s3|ecs|fargate|ecr)\b",
    "Docker": r"\bdocker\b|\bcontainers?\b",
    "CI/CD": r"\bci\s*/?\s*cd\b|\bcontinuous\s+integration\b|\bgithub\s+actions\b",
    "Git": r"\bgit\b|\bgithub\b",
    "DSA": r"\b(?:data\s+structures|algorithms|\bdsa\b)\b",
    "System Design": r"\bsystem\s+design\b|\boop\b|\bobject[- ]oriented\b",
    "Kubernetes": r"\bkubernetes\b|\bk8s\b",
    "Go": r"\bgolang\b|\bgo\s+language\b",
}

_COMPILED_SKILLS: dict[str, re.Pattern[str]] = {
    k: re.compile(pat, re.IGNORECASE) for k, pat in SKILL_CANONICAL_PATTERNS.items()
}

_HIGH_FIT_TITLE_PATTERNS: list[tuple[re.Pattern[str], int, str]] = [
    (re.compile(r"\b(?:software\s+(?:development\s+)?engineer|sde|swe)\b", re.IGNORECASE), 32, "Core Software Engineer match"),
    (re.compile(r"\b(?:backend|back[- ]end|full[- ]?stack|fullstack|frontend|front[- ]end)\b", re.IGNORECASE), 30, "Full-Stack/Backend/Frontend match"),
    (re.compile(r"\b(?:ai|llm|genai|machine\s+learning|ml|data\s+&\s+ai|nlp)\s+(?:engineer|developer|intern|research)\b", re.IGNORECASE), 32, "AI/LLM Engineer match"),
    (re.compile(r"\b(?:associate\s+software|new\s+grad|graduate\s+engineer|ui\s+developer|web\s+developer)\b", re.IGNORECASE), 28, "New Grad / Associate SWE match"),
    (re.compile(r"\b(?:data\s+analyst|business\s+intelligence|analytics\s+engineer|bi\s+developer)\b", re.IGNORECASE), 24, "Data & Analytics match (matches Bourntec/CSM Tech internships)"),
    (re.compile(r"\b(?:cloud|devops|platform|infrastructure|site\s+reliability|sre)\s+engineer\b", re.IGNORECASE), 24, "Cloud/DevOps match (matches AWS ECS/Docker project)"),
    (re.compile(r"\b(?:sdet|qa\s+engineer|test\s+engineer|automation\s+engineer)\b", re.IGNORECASE), 20, "Automation/SDET match"),
    (re.compile(r"\b(?:sql\s+developer|python\s+developer|java\s+developer|react\s+developer|node\.?js\s+developer)\b", re.IGNORECASE), 28, "Language/Stack developer match"),
    (re.compile(r"\b(?:fresher(?:'s)?|software\s+engineering\s+roles?)\b", re.IGNORECASE), 24, "Fresher / Engineering role"),
    (re.compile(r"\b(?:product\s+support\s+engineer|solutions\s+engineer|customer\s+engineer|forward\s+deployed)\b", re.IGNORECASE), 14, "Technical customer/solutions role"),
]


@dataclass
class MatchScoreResult:
    score: int
    extracted_skills: list[str]
    matched_skills: list[str]
    missing_skills: list[str]
    explanation: str


def extract_skills(text: str) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    for skill, pat in _COMPILED_SKILLS.items():
        if pat.search(text):
            found.append(skill)
    return found


def score_job_against_profile(
    profile: CandidateProfile,
    title: str,
    description: str,
    domain: str,
    location_eligible: bool,
    fresher_eligible: bool,
    domain_eligible: bool,
    has_direct_ats: bool,
    is_new_incoming: bool,
) -> MatchScoreResult:
    desc_text = strip_html(description)
    combined = f"{title} {domain} {desc_text}"
    job_skills = extract_skills(combined)

    profile_skills_lower = {s.strip().lower() for s in profile.skills}
    # Normalize profile canonical names via SKILL_CANONICAL_PATTERNS too
    profile_canonical = set(extract_skills(" ".join(profile.skills))) | {
        s.strip() for s in profile.skills if s.strip()
    }
    profile_canonical_lower = {s.lower() for s in profile_canonical}

    matched: list[str] = []
    missing: list[str] = []
    for sk in job_skills:
        if sk.lower() in profile_canonical_lower or sk.lower() in profile_skills_lower:
            matched.append(sk)
        else:
            missing.append(sk)

    # 1. Role & Domain Alignment (0 - 35 pts)
    role_pts = 10
    role_note = "General technical role"
    for pat, pts, label in _HIGH_FIT_TITLE_PATTERNS:
        if pat.search(title or ""):
            role_pts = max(role_pts, pts)
            role_note = label
            break
    if not domain_eligible:
        role_pts = 0
        role_note = "Outside software/AI/data engineering domain"

    # 2. Skill Overlap Score (0 - 45 pts)
    if job_skills:
        ratio = len(matched) / len(job_skills)
        # Boost when multiple core skills overlap even in long JDs
        skill_pts = min(45, round(ratio * 35 + min(len(matched), 5) * 2.5))
    else:
        # Bare spreadsheet listing without JD: rely cleanly on role title & domain fit
        if role_pts >= 28:
            skill_pts = 28
        elif role_pts >= 20:
            skill_pts = 22
        else:
            skill_pts = 12

    # 3. Location & Eligibility Fit (0 - 12 pts)
    fit_pts = 0
    if location_eligible:
        fit_pts += 6
    if fresher_eligible:
        fit_pts += 6

    # 4. Direct ATS / Freshness bonus (0 - 8 pts)
    ops_pts = (5 if has_direct_ats else 2) + (3 if is_new_incoming else 0)

    total = max(0, min(100, role_pts + skill_pts + fit_pts + ops_pts))
    if not domain_eligible:
        total = min(total, 20)
    elif not fresher_eligible:
        total = min(total, 48)

    explanation = f"{role_note}; {len(matched)}/{len(job_skills)} JD skills matched"
    return MatchScoreResult(
        score=total,
        extracted_skills=job_skills,
        matched_skills=matched,
        missing_skills=missing,
        explanation=explanation,
    )


def build_tailored_cover_letter(
    profile: CandidateProfile,
    company: str,
    title: str,
    matched_skills: list[str],
) -> str:
    skills_str = ", ".join(matched_skills[:6]) if matched_skills else "Java (Spring Boot), Python, React.js, SQL, AWS, and AI/LLM integration"
    return (
        f"Dear {company} Hiring Team,\n\n"
        f"I am writing to express my interest in the {title} role at {company}. "
        f"I am a 2026 B.Tech Computer Science and Engineering graduate from {profile.college} "
        f"(CGPA: {profile.cgpa}) with hands-on internship and project experience across {skills_str}.\n\n"
        "During my Data and AI Internship at CSM Tech and Data Analyst Internship at Bourntec Solutions Inc., "
        "I built LangChain RAG pipelines that lowered LLM response latency by 25%, automated Python data workflows "
        "saving 15+ hours weekly, and shortened reporting turnaround by 40-50%. I also engineered full-stack and "
        "cloud-native projects including a Spring Boot + React + Gemini Email Writer Assistant and an AWS ECS/Fargate/S3 "
        "Docker deployment platform.\n\n"
        f"I would welcome the opportunity to contribute to {company} as a motivated fresher ready to ramp up quickly "
        "and deliver clean, reliable engineering work.\n\n"
        f"Sincerely,\n{profile.full_name}\n{profile.email} | {profile.phone}"
    )
