"""
Controlled before/after resume enhancement suggestions (Blueprint Section 7.5).
Never fabricates metrics, tools, or achievements; requires explicit user acceptance.
"""

from copy import deepcopy
from apps.ai_engine.services.manager import generate_structured
from apps.resumes.models import Resume, ResumeEnhancementSuggestion
from apps.resumes.services.schema import create_resume_version, normalize_resume_content, resume_to_plain_text


def validate_enhancement_payload(raw: dict) -> tuple[dict, list[str]]:
    """Validate AI enhancement suggestions payload."""
    warnings: list[str] = []
    raw_items = raw.get("suggestions")
    if not isinstance(raw_items, list):
        raise ValueError("Enhancement output must contain a 'suggestions' list.")

    cleaned = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        original_text = str(item.get("original_text", "")).strip()
        suggested_text = str(item.get("suggested_text", "")).strip()
        source_section = str(item.get("source_section", "general")).strip().lower() or "general"
        reason = str(item.get("reason", "")).strip()
        metric_question = str(item.get("metric_question", "")).strip()
        if original_text and suggested_text:
            cleaned.append(
                {
                    "source_section": source_section[:80],
                    "original_text": original_text,
                    "suggested_text": suggested_text,
                    "reason": reason,
                    "metric_question": metric_question,
                }
            )
    if not cleaned:
        warnings.append("No actionable rewrite suggestions were returned.")
    return {"suggestions": cleaned}, warnings


def build_enhancement_prompt(resume: Resume) -> str:
    resume_text = resume_to_plain_text(resume)
    return f"""Propose concise, truthful before/after wording improvements for the resume below.
Return ONLY a JSON object with this exact schema:
{{
  "suggestions": [
    {{
      "source_section": "summary|experience|projects|skills|education",
      "original_text": "Exact sentence or bullet copied from the resume",
      "suggested_text": "Improved wording using ONLY facts already present",
      "reason": "Why this phrasing is clearer or stronger",
      "metric_question": "Optional question asking the user for a real metric if helpful, otherwise empty string"
    }}
  ]
}}

STRICT RULES:
- Rewrite ONLY facts already present in the resume.
- NEVER invent numbers, percentages, team sizes, revenue, users, tools, or responsibilities.
- If a metric would strengthen a bullet, ask for the real metric in metric_question instead of inventing one.
- Keep original_text faithful to the source so the user can compare before and after.

RESUME CONTENT:
{resume_text[:14000]}
"""


def generate_enhancement_suggestions(
    user,
    resume: Resume,
    provider: str | None = None,
    model: str | None = None,
    adapter_override=None,
) -> tuple[list[ResumeEnhancementSuggestion], dict]:
    """Call AI provider to create pending before/after suggestions without mutating the resume."""
    prompt = build_enhancement_prompt(resume)
    envelope = generate_structured(
        prompt=prompt,
        schema=validate_enhancement_payload,
        provider=provider,
        model=model,
        user=user,
        feature_key="resume_analysis",
        adapter_override=adapter_override,
    )
    if envelope["status"] != "success":
        return [], envelope

    created = []
    for item in envelope["result"]["suggestions"]:
        obj = ResumeEnhancementSuggestion.objects.create(
            user=user,
            resume=resume,
            source_section=item["source_section"],
            original_text=item["original_text"],
            suggested_text=item["suggested_text"],
            reason=item["reason"],
            metric_question=item["metric_question"],
            status=ResumeEnhancementSuggestion.STATUS_PENDING,
            provider=envelope["provider"],
            model=envelope["model"],
        )
        created.append(obj)
    return created, envelope


def _replace_text_in_content(content: dict, original: str, replacement: str, section: str) -> bool:
    """Safely replace matching text inside structured_content; returns True if a match was updated."""
    orig_norm = original.strip()
    if not orig_norm:
        return False

    basics = content.get("basics", {})
    if section in ("summary", "basics", "general") and basics.get("summary", "").strip():
        if orig_norm in basics["summary"]:
            basics["summary"] = basics["summary"].replace(orig_norm, replacement, 1)
            return True

    for exp in content.get("experience", []):
        if exp.get("description") and orig_norm in exp["description"]:
            exp["description"] = exp["description"].replace(orig_norm, replacement, 1)
            return True
        bullets = exp.get("bullets", [])
        for i, b in enumerate(bullets):
            if orig_norm == b.strip() or orig_norm in b:
                bullets[i] = b.replace(orig_norm, replacement, 1) if orig_norm in b else replacement
                return True

    for proj in content.get("projects", []):
        if proj.get("description") and orig_norm in proj["description"]:
            proj["description"] = proj["description"].replace(orig_norm, replacement, 1)
            return True
        bullets = proj.get("bullets", [])
        for i, b in enumerate(bullets):
            if orig_norm == b.strip() or orig_norm in b:
                bullets[i] = b.replace(orig_norm, replacement, 1) if orig_norm in b else replacement
                return True

    for edu in content.get("education", []):
        if edu.get("description") and orig_norm in edu["description"]:
            edu["description"] = edu["description"].replace(orig_norm, replacement, 1)
            return True

    # If the suggestion targeted summary and summary was previously empty or differed, update summary cleanly
    if section == "summary":
        basics["summary"] = replacement
        return True

    return False


def accept_suggestion(suggestion: ResumeEnhancementSuggestion, edited_text: str | None = None) -> bool:
    """
    Accept a suggestion (with optional user edits), update resume content, and save a new version snapshot.
    Returns True if exact text was matched & replaced in structured content, False if recorded in summary/notes.
    """
    final_text = (edited_text if edited_text is not None else suggestion.suggested_text).strip()
    if not final_text:
        final_text = suggestion.suggested_text

    resume = suggestion.resume
    content = normalize_resume_content(deepcopy(resume.structured_content))
    matched = _replace_text_in_content(content, suggestion.original_text, final_text, suggestion.source_section)

    if not matched and not resume.structured_content.get("experience") and not resume.structured_content.get("projects"):
        # For uploaded resumes whose structured sections haven't been split yet, also append/update raw text safely
        if suggestion.original_text in (resume.extracted_raw_text or ""):
            resume.extracted_raw_text = resume.extracted_raw_text.replace(suggestion.original_text, final_text, 1)
            matched = True

    resume.structured_content = normalize_resume_content(content)
    resume.save(update_fields=["structured_content", "extracted_raw_text", "updated_at"])
    create_resume_version(resume, change_summary=f"Accepted AI suggestion ({suggestion.source_section})")

    suggestion.edited_text = final_text
    suggestion.status = ResumeEnhancementSuggestion.STATUS_ACCEPTED
    suggestion.save(update_fields=["edited_text", "status", "updated_at"])
    return matched


def reject_suggestion(suggestion: ResumeEnhancementSuggestion) -> None:
    """Reject a suggestion without modifying resume content."""
    suggestion.status = ResumeEnhancementSuggestion.STATUS_REJECTED
    suggestion.save(update_fields=["status", "updated_at"])


def _validate_improved_resume_payload(raw: dict) -> tuple[dict, list[str]]:
    """Validate and normalize full improved resume JSON against Section 5.2 schema."""
    if not isinstance(raw, dict):
        raise ValueError("Improved resume output must be a JSON object.")
    # Support either {"resume": {...}} or direct Section 5.2 object
    candidate = raw.get("resume") if isinstance(raw.get("resume"), dict) else raw
    normalized = normalize_resume_content(candidate)
    has_substance = any(
        [
            normalized["basics"].get("full_name"),
            normalized["basics"].get("summary"),
            normalized["experience"],
            normalized["projects"],
            normalized["education"],
            normalized["skills"],
        ]
    )
    if not has_substance:
        raise ValueError("AI output did not contain structured resume sections.")
    return normalized, []


def generate_improved_resume_from_analysis(
    user,
    analysis,
    user_answers: list[tuple[str, str]] | None = None,
    additional_notes: str = "",
    provider: str | None = None,
    model: str | None = None,
    selected_template: str | None = None,
    adapter_override=None,
) -> tuple[bool, dict]:
    """
    Generate a full improved structured resume from an analysis review + optional user answers.
    Preserves original version in ResumeVersion before saving the improved version.
    """
    resume = analysis.resume
    source_text = (analysis.extracted_text or resume.extracted_raw_text or resume_to_plain_text(resume)).strip()
    if len(source_text) < 20:
        return False, {
            "status": "error",
            "provider": provider or "",
            "model": model or "",
            "result": {},
            "warnings": [],
            "error_category": "empty_content",
            "error_message": "Not enough resume text available to generate an improved version.",
        }

    findings = analysis.findings or {}
    issues_lines = []
    for issue in (findings.get("issues") or [])[:12]:
        if isinstance(issue, dict):
            issues_lines.append(f"- [{issue.get('section', 'General')}] {issue.get('problem', '')} -> {issue.get('recommendation', '')}")

    answers_lines = []
    for q, a in (user_answers or []):
        if a and a.strip():
            answers_lines.append(f"Q: {q}\nUser Real Answer: {a.strip()}")
    if additional_notes and additional_notes.strip():
        answers_lines.append(f"Additional User Facts: {additional_notes.strip()}")

    answers_block = "\n".join(answers_lines) if answers_lines else "None provided (improve strictly using existing resume facts)."

    prompt = f"""Rewrite and structure the candidate's resume into an improved, clean, ATS-friendly JSON object using ONLY the real facts from the source resume and the user's explicit answers below.

Return ONLY a JSON object matching this exact schema:
{{
  "basics": {{
    "full_name": "",
    "headline": "",
    "email": "",
    "phone": "",
    "location": "",
    "website": "",
    "github": "",
    "linkedin": "",
    "summary": ""
  }},
  "education": [
    {{"institution": "", "degree": "", "field_of_study": "", "location": "", "start_date": "", "end_date": "", "grade": "", "description": ""}}
  ],
  "experience": [
    {{"company": "", "role": "", "employment_type": "", "location": "", "start_date": "", "end_date": "", "description": "", "bullets": [""]}}
  ],
  "projects": [
    {{"title": "", "role": "", "technologies": "", "project_url": "", "start_date": "", "end_date": "", "description": "", "bullets": [""]}}
  ],
  "skills": [
    {{"name": "", "category": "Technical", "proficiency": ""}}
  ],
  "certifications": [
    {{"name": "", "issuer": "", "issue_date": "", "credential_url": ""}}
  ],
  "achievements": [""],
  "volunteering": [""],
  "publications": [""],
  "languages": [""]
}}

STRICT TRUTH-FIRST RULES:
- Include ONLY qualifications, employers, dates, tools, skills, and numbers that appear in SOURCE RESUME TEXT or USER ANSWERS.
- NEVER fabricate metrics, percentages, employers, or skills.
- Improve clarity, action verbs, bullet structure, and summary quality based on the REVIEW RECOMMENDATIONS.

REVIEW RECOMMENDATIONS TO ADDRESS:
{chr(10).join(issues_lines) if issues_lines else 'General clarity and structure.'}

USER ANSWERS / EXTRA FACTS:
{answers_block}

SOURCE RESUME TEXT:
{source_text[:12000]}
"""

    envelope = generate_structured(
        prompt=prompt,
        schema=_validate_improved_resume_payload,
        provider=provider or analysis.provider or None,
        model=model or analysis.model or None,
        user=user,
        feature_key="resume_analysis",
        adapter_override=adapter_override,
    )
    if envelope["status"] != "success":
        return False, envelope

    # Preserve pre-improvement snapshot if none exists yet
    if not resume.versions.exists():
        create_resume_version(resume, change_summary="Original before AI improvement")

    resume.structured_content = normalize_resume_content(envelope["result"])
    if selected_template and selected_template in dict(Resume.TEMPLATE_CHOICES):
        resume.selected_template = selected_template
    resume.save()
    create_resume_version(resume, change_summary=f"AI Improved from Analysis #{analysis.pk}")
    return True, envelope
