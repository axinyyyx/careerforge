"""
LinkedIn profile manual/PDF import parsing and AI optimization service.
Never automates LinkedIn login, scraping, or direct profile modification.
"""

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from django.conf import settings

from apps.ai_engine.services.manager import generate_structured
from apps.linkedin.models import LinkedInAnalysis, LinkedInProfile
from apps.profiles.services import get_or_create_user_profile


class LinkedInImportError(Exception):
    """Safe error raised when importing an exported LinkedIn PDF fails."""


def parse_linkedin_pdf(uploaded_file) -> str:
    """Validate and extract text from any user-exported LinkedIn PDF (including scanned PDFs via OCR)."""
    from apps.resumes.services.parsing import ResumeParsingError, extract_pdf_text_universal

    if uploaded_file is None:
        raise LinkedInImportError("Please select an exported LinkedIn PDF file.")
    ext = Path(getattr(uploaded_file, "name", "") or "").suffix.lower()
    if ext != ".pdf":
        raise LinkedInImportError("Only exported .pdf files are supported for LinkedIn import.")
    max_bytes = getattr(settings, "MAX_RESUME_UPLOAD_BYTES", 10 * 1024 * 1024)
    size = getattr(uploaded_file, "size", 0) or 0
    if size <= 0 or size > max_bytes:
        raise LinkedInImportError("Uploaded PDF is empty or exceeds the maximum file size limit.")

    uploaded_file.seek(0)
    raw = uploaded_file.read()
    uploaded_file.seek(0)

    try:
        text, _ = extract_pdf_text_universal(raw)
        return text
    except ResumeParsingError as exc:
        raise LinkedInImportError(str(exc)) from exc


def prefill_linkedin_from_career_profile(user) -> dict:
    """Create initial LinkedIn fields solely from saved Career Profile data."""
    profile = get_or_create_user_profile(user)
    experiences = [
        f"{exp.role} at {exp.company}: {exp.description or exp.achievements}".strip()
        for exp in user.experiences.all()
    ]
    projects = [
        f"{p.title} ({p.technologies}): {p.description or p.outcomes}".strip()
        for p in user.projects.all()
    ]
    educations = [
        f"{e.degree} {e.field_of_study} - {e.institution}".strip()
        for e in user.educations.all()
    ]
    skills = [s.name for s in user.skills.all()]
    return {
        "headline": profile.headline,
        "about": profile.summary,
        "experience": experiences,
        "education": educations,
        "projects": projects,
        "skills": skills,
    }


def validate_linkedin_payload(raw: dict) -> tuple[dict, list[str]]:
    """Validate Blueprint Section 7.6 LinkedIn analysis JSON contract."""
    warnings: list[str] = []
    raw_score = raw.get("profile_score", 0)
    if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
        raise ValueError("LinkedIn analysis response is missing a numeric 'profile_score'.")
    score = Decimal(str(max(0, min(100, raw_score)))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def _str_list(key: str) -> list[str]:
        val = raw.get(key) or []
        if not isinstance(val, list):
            return []
        return [str(x).strip() for x in val if str(x).strip()]

    validated = {
        "profile_score": float(score),
        "headline_options": _str_list("headline_options"),
        "about_rewrite": str(raw.get("about_rewrite", "")).strip(),
        "experience_rewrites": _str_list("experience_rewrites"),
        "project_rewrites": _str_list("project_rewrites"),
        "skill_recommendations": _str_list("skill_recommendations"),
        "keyword_suggestions": _str_list("keyword_suggestions"),
        "questions_for_user": _str_list("questions_for_user"),
    }
    return validated, warnings


def _build_linkedin_prompt(li_profile: LinkedInProfile) -> str:
    sections = [
        f"TARGET ROLE: {li_profile.target_role or 'General career clarity'}",
        f"HEADLINE: {li_profile.headline}",
        f"ABOUT:\n{li_profile.about}",
        f"EXPERIENCE:\n" + "\n".join(li_profile.experience or []),
        f"PROJECTS:\n" + "\n".join(li_profile.projects or []),
        f"EDUCATION:\n" + "\n".join(li_profile.education or []),
        f"SKILLS:\n" + ", ".join(li_profile.skills or []),
    ]
    if li_profile.raw_imported_text:
        sections.append(f"IMPORTED PDF TEXT:\n{li_profile.raw_imported_text[:6000]}")
    body = "\n\n".join(sections)

    return f"""Review and optimise the following LinkedIn profile content for the user's target role.
Return ONLY a JSON object matching this exact schema:
{{
  "profile_score": 0,
  "headline_options": ["Option 1", "Option 2", "Option 3"],
  "about_rewrite": "Copy-ready About section grounded strictly in provided facts",
  "experience_rewrites": ["Improved experience summary/bullet based only on given facts"],
  "project_rewrites": ["Improved project summary based only on given facts"],
  "skill_recommendations": ["Relevant skills to highlight or consider verifying"],
  "keyword_suggestions": ["Searchable role keywords grounded in their domain"],
  "questions_for_user": ["Questions asking for real missing metrics or outcomes"]
}}

STRICT RULES:
- Use ONLY facts already present in the provided LinkedIn content.
- NEVER invent employers, degrees, certifications, tools, or metrics.
- Keep headline_options, about_rewrite, experience_rewrites, and project_rewrites copy-ready so the user can review, edit, and paste manually into LinkedIn.

LINKEDIN CONTENT:
{body[:13000]}
"""


def run_linkedin_analysis(
    user,
    li_profile: LinkedInProfile,
    provider: str | None = None,
    model: str | None = None,
    adapter_override=None,
) -> LinkedInAnalysis:
    analysis = LinkedInAnalysis.objects.create(
        user=user,
        profile=li_profile,
        provider=(provider or ""),
        model=(model or ""),
        status=LinkedInAnalysis.STATUS_PENDING,
    )

    has_text = any(
        [
            li_profile.headline.strip(),
            li_profile.about.strip(),
            li_profile.experience,
            li_profile.projects,
            li_profile.raw_imported_text.strip(),
        ]
    )
    if not has_text:
        analysis.status = LinkedInAnalysis.STATUS_FAILED
        analysis.error_category = "empty_content"
        analysis.error_message = "Add your headline, About section, experience, or import an exported PDF first."
        analysis.save()
        return analysis

    envelope = generate_structured(
        prompt=_build_linkedin_prompt(li_profile),
        schema=validate_linkedin_payload,
        provider=provider,
        model=model,
        user=user,
        feature_key="linkedin",
        adapter_override=adapter_override,
    )
    analysis.provider = envelope["provider"]
    analysis.model = envelope["model"]

    if envelope["status"] == "success":
        res = envelope["result"]
        analysis.score = Decimal(str(res["profile_score"]))
        analysis.suggestions = {
            "headline_options": res["headline_options"],
            "about_rewrite": res["about_rewrite"],
            "experience_rewrites": res["experience_rewrites"],
            "project_rewrites": res["project_rewrites"],
            "skill_recommendations": res["skill_recommendations"],
        }
        analysis.findings = {
            "keyword_suggestions": res["keyword_suggestions"],
            "questions_for_user": res["questions_for_user"],
            "warnings": envelope.get("warnings", []),
        }
        analysis.status = LinkedInAnalysis.STATUS_COMPLETED
    else:
        analysis.status = LinkedInAnalysis.STATUS_FAILED
        analysis.error_category = envelope["error_category"]
        analysis.error_message = envelope["error_message"]

    analysis.save()
    return analysis


def generate_post_draft(
    user,
    facts_text: str,
    topic: str = "",
    provider: str | None = None,
    model: str | None = None,
    adapter_override=None,
) -> dict:
    """Content Studio (P2): Generate a factual LinkedIn post draft solely from user-provided facts."""
    def _validate_post(raw: dict) -> tuple[dict, list[str]]:
        draft = str(raw.get("post_draft", "")).strip()
        if not draft:
            raise ValueError("AI response did not include 'post_draft'.")
        hashtags = [str(h).strip() for h in (raw.get("hashtags") or []) if str(h).strip()]
        return {"post_draft": draft, "hashtags": hashtags}, []

    prompt = f"""Write a concise, authentic LinkedIn post draft using ONLY the user-provided facts below.
Return ONLY JSON: {{"post_draft": "...", "hashtags": ["#example"]}}.
Do NOT invent metrics, awards, or outcomes not stated in the facts.

TOPIC: {topic or 'Project / Career Milestone'}
USER-PROVIDED FACTS:
{facts_text[:4000]}
"""
    return generate_structured(
        prompt=prompt,
        schema=_validate_post,
        provider=provider,
        model=model,
        user=user,
        feature_key="linkedin",
        adapter_override=adapter_override,
    )
