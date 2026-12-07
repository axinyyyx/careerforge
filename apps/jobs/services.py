"""
Explainable Job Description Matching service (Blueprint Section 7.7).
Compares genuine saved resume or profile facts against a pasted JD.
"""

from decimal import Decimal, ROUND_HALF_UP
from apps.ai_engine.services.manager import generate_structured
from apps.jobs.models import JobMatch
from apps.resumes.models import Resume
from apps.resumes.services.schema import build_resume_content_from_profile, resume_to_plain_text


def validate_job_match_payload(raw: dict) -> tuple[dict, list[str]]:
    """Validate Blueprint Section 7.7 job match JSON output."""
    warnings: list[str] = []
    raw_score = raw.get("match_score")
    if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
        raise ValueError("Job match response is missing a numeric 'match_score'.")
    score = Decimal(str(max(0, min(100, raw_score)))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def _str_list(key: str) -> list[str]:
        val = raw.get(key) or []
        if not isinstance(val, list):
            return []
        return [str(x).strip() for x in val if str(x).strip()]

    validated = {
        "match_score": float(score),
        "score_explanation": str(raw.get("score_explanation", "")).strip(),
        "matched_skills": _str_list("matched_skills"),
        "partially_matched_skills": _str_list("partially_matched_skills"),
        "missing_skills": _str_list("missing_skills"),
        "relevant_evidence": _str_list("relevant_evidence"),
        "recommendations": _str_list("recommendations"),
        "questions_for_user": _str_list("questions_for_user"),
    }
    return validated, warnings


def _profile_plain_text(user) -> str:
    temp_resume = Resume(user=user, title="Career Profile", structured_content=build_resume_content_from_profile(user))
    return resume_to_plain_text(temp_resume)


def _build_job_match_prompt(candidate_text: str, job_title: str, company: str, jd: str) -> str:
    return f"""Compare the candidate's real background against the target job description.
Return ONLY a JSON object matching this exact schema:
{{
  "match_score": 0,
  "score_explanation": "Clear, honest explanation noting this is an estimate, not a hiring guarantee.",
  "matched_skills": ["Skills clearly demonstrated in the candidate's text"],
  "partially_matched_skills": ["Related or foundational skills that only partially cover a JD requirement"],
  "missing_skills": ["JD requirements not present in the candidate's text"],
  "relevant_evidence": ["Specific project, role, or course evidence from the candidate's text"],
  "recommendations": ["Practical next steps, e.g. how to highlight real relevant projects or skills to learn"],
  "questions_for_user": ["Questions asking if the candidate actually has unmentioned experience with X"]
}}

STRICT RULES:
- NEVER claim the candidate has a skill or experience unless it appears in CANDIDATE BACKGROUND.
- Explain both strengths and real gaps honestly.

TARGET ROLE: {job_title}{f' at {company}' if company else ''}
JOB DESCRIPTION:
{jd[:6000]}

CANDIDATE BACKGROUND:
{candidate_text[:10000]}
"""


def run_job_match(
    user,
    job_title: str,
    job_description: str,
    company: str = "",
    resume: Resume | None = None,
    provider: str | None = None,
    model: str | None = None,
    adapter_override=None,
) -> JobMatch:
    candidate_text = resume_to_plain_text(resume) if resume is not None else _profile_plain_text(user)
    match = JobMatch.objects.create(
        user=user,
        resume=resume,
        job_title=job_title.strip(),
        company=company.strip(),
        job_description=job_description.strip(),
        provider=(provider or ""),
        model=(model or ""),
        status=JobMatch.STATUS_PENDING,
    )

    if len(candidate_text.strip()) < 20:
        match.status = JobMatch.STATUS_FAILED
        match.error_category = "empty_content"
        match.error_message = (
            "Your selected resume or profile does not have enough content yet. "
            "Add details to your Career Profile or choose a populated resume."
        )
        match.save()
        return match

    envelope = generate_structured(
        prompt=_build_job_match_prompt(candidate_text, job_title, company, job_description),
        schema=validate_job_match_payload,
        provider=provider,
        model=model,
        user=user,
        feature_key="job_match",
        adapter_override=adapter_override,
    )
    match.provider = envelope["provider"]
    match.model = envelope["model"]

    if envelope["status"] == "success":
        res = envelope["result"]
        match.score = Decimal(str(res["match_score"]))
        match.matched_skills = res["matched_skills"]
        match.gaps = {
            "score_explanation": res["score_explanation"],
            "partially_matched_skills": res["partially_matched_skills"],
            "missing_skills": res["missing_skills"],
            "relevant_evidence": res["relevant_evidence"],
        }
        match.suggestions = {
            "recommendations": res["recommendations"],
            "questions_for_user": res["questions_for_user"],
            "warnings": envelope.get("warnings", []),
        }
        match.status = JobMatch.STATUS_COMPLETED
    else:
        match.status = JobMatch.STATUS_FAILED
        match.error_category = envelope["error_category"]
        match.error_message = envelope["error_message"]

    match.save()
    return match
