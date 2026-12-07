import datetime
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction

from apps.profiles.models import Certification, Education, Project, Skill, UserProfile
from apps.profiles.services import get_or_create_user_profile

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class BCETHubError(Exception):
    """Base error for BCETHub portfolio import."""


class BCETHubConfigError(BCETHubError):
    """Raised when server BCETHub configuration is missing."""


class BCETHubInputError(BCETHubError):
    """Raised when the user provides an invalid BCETHub username or profile URL."""


class BCETHubNotFoundError(BCETHubError):
    """Raised when the requested BCETHub portfolio does not exist."""


class BCETHubFetchError(BCETHubError):
    """Raised when the remote BCETHub API fails or returns unexpected data."""


def extract_bcethub_username(raw_input: str) -> str:
    """
    Extract and validate a BCETHub username from either a plain handle
    (e.g., 'rishabhsahill' or '@rishabhsahill') or a BCETHub profile URL
    (e.g., 'https://bcet.pythonanywhere.com/profile/rishabhsahill/').
    """
    value = (raw_input or "").strip()
    if not value:
        raise BCETHubInputError("Enter a BCETHub username or profile URL.")

    candidate = value
    if "://" in value or "/" in value:
        parsed = urlparse(value if "://" in value else f"https://{value.lstrip('/')}")
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise BCETHubInputError("Enter a valid BCETHub username or http(s) profile URL.")

        configured_host = urlparse(getattr(settings, "BCETHUB_BASE_URL", "")).netloc.lower()
        host = parsed.netloc.lower()
        allowed_hosts = {"bcet.pythonanywhere.com"}
        if configured_host:
            allowed_hosts.add(configured_host)
        if host not in allowed_hosts:
            raise BCETHubInputError(
                "Please enter a BCETHub username or a valid BCETHub profile URL."
            )

        segments = [seg for seg in parsed.path.split("/") if seg]
        if not segments:
            raise BCETHubInputError("Could not find a username in that BCETHub URL.")
        candidate = segments[-1]

    candidate = candidate.lstrip("@").strip()
    if candidate in {".", ".."} or not USERNAME_RE.fullmatch(candidate):
        raise BCETHubInputError(
            "Invalid BCETHub username. Use letters, numbers, underscores, hyphens, or dots only."
        )
    return candidate


def fetch_bcethub_profile(username: str) -> dict:
    """Fetch portfolio JSON from BCETHub using server-side credentials only."""
    clean_username = extract_bcethub_username(username)
    base_url = getattr(settings, "BCETHUB_BASE_URL", "").strip().rstrip("/")
    api_key = getattr(settings, "BCETHUB_API_KEY", "").strip()
    timeout = int(getattr(settings, "BCETHUB_REQUEST_TIMEOUT_SECONDS", 20))

    if not base_url or not api_key:
        raise BCETHubConfigError(
            "BCETHub integration is not configured yet. Ask the site administrator to set BCETHUB_BASE_URL and BCETHUB_API_KEY in .env."
        )

    endpoint = f"{base_url}/api/p/{quote(api_key, safe='')}/{quote(clean_username, safe='')}/"
    req = Request(
        endpoint,
        headers={
            "Accept": "application/json",
            "User-Agent": "CareerForgeAI/1.0",
        },
        method="GET",
    )

    try:
        with urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            body = resp.read().decode("utf-8")
    except HTTPError as exc:
        if exc.code == 404:
            raise BCETHubNotFoundError(
                f"No BCETHub portfolio was found for '{clean_username}'."
            ) from exc
        if exc.code in {401, 403}:
            raise BCETHubFetchError(
                "BCETHub rejected the server API credentials. Check BCETHUB_API_KEY configuration."
            ) from exc
        raise BCETHubFetchError(
            f"BCETHub returned HTTP {exc.code} while fetching the portfolio."
        ) from exc
    except URLError as exc:
        raise BCETHubFetchError(
            "Could not reach BCETHub right now. Please try again in a moment."
        ) from exc
    except Exception as exc:
        raise BCETHubFetchError("Unexpected error while connecting to BCETHub.") from exc

    if status >= 400:
        raise BCETHubFetchError(f"BCETHub returned status {status}.")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise BCETHubFetchError("BCETHub returned an invalid JSON response.") from exc

    if not isinstance(payload, dict):
        raise BCETHubFetchError("Unexpected BCETHub portfolio payload format.")

    if payload.get("is_blocked"):
        raise BCETHubFetchError("This BCETHub portfolio is currently blocked or unavailable.")

    return payload


def _clean_bio_markdown(raw_bio: str) -> str:
    """Convert light Markdown in BCETHub bio into clean plain-text paragraphs for resumes."""
    if not raw_bio:
        return ""
    lines = []
    for line in raw_bio.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if stripped in {"---", "***", "___"}:
            lines.append("")
            continue
        stripped = re.sub(r"^#{1,6}\s*", "", stripped)
        stripped = re.sub(r"^>\s*", "", stripped)
        stripped = stripped.replace("**", "").replace("__", "")
        lines.append(stripped)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _clean_url(raw_url: str) -> str:
    val = (raw_url or "").strip()
    if not val:
        return ""
    parsed = urlparse(val)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return val
    return ""


def _parse_iso_date(raw_date) -> datetime.date | None:
    if not raw_date or not isinstance(raw_date, str):
        return None
    try:
        return datetime.date.fromisoformat(raw_date.strip()[:10])
    except ValueError:
        return None


def _parse_year_date(raw_year) -> datetime.date | None:
    if raw_year is None or raw_year == "":
        return None
    try:
        year = int(raw_year)
    except (TypeError, ValueError):
        return None
    if 1950 <= year <= 2100:
        return datetime.date(year, 1, 1)
    return None


def _parse_skills_list(raw_skills) -> list[str]:
    if isinstance(raw_skills, str):
        items = raw_skills.split(",")
    elif isinstance(raw_skills, list):
        items = [str(item.get("name", item) if isinstance(item, dict) else item) for item in raw_skills]
    else:
        return []

    seen = set()
    cleaned = []
    for item in items:
        name = item.strip()
        if not name:
            continue
        key = name.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(name[:100])
    return cleaned


@transaction.atomic
def import_bcethub_profile_for_user(user, payload: dict) -> dict:
    """
    Import or merge a BCETHub portfolio JSON payload into the user's CareerForge
    profile, education, projects, skills, and certifications without duplicating records.
    """
    profile = get_or_create_user_profile(user)

    full_name = (payload.get("full_name") or "").strip()
    if full_name:
        parts = full_name.split()
        user.first_name = parts[0][:150]
        user.last_name = " ".join(parts[1:])[:150]
        user.save(update_fields=["first_name", "last_name"])

    headline = (payload.get("headline") or "").strip()
    if headline:
        profile.headline = headline[:180]

    bio_text = _clean_bio_markdown(payload.get("bio") or "")
    if bio_text:
        profile.summary = bio_text

    website = _clean_url(payload.get("website") or "")
    if website:
        profile.website = website

    github = _clean_url(payload.get("github") or "")
    if github:
        profile.github_url = github

    linkedin = _clean_url(payload.get("linkedin") or "")
    if linkedin:
        profile.linkedin_url = linkedin

    bcet_username = (payload.get("username") or "").strip()
    base_url = getattr(settings, "BCETHUB_BASE_URL", "").strip().rstrip("/")
    if bcet_username and base_url and not profile.portfolio_url:
        profile.portfolio_url = f"{base_url}/profile/{bcet_username}/"

    if profile.onboarding_status in {UserProfile.ONBOARDING_PENDING, UserProfile.ONBOARDING_SKIPPED}:
        profile.onboarding_status = UserProfile.ONBOARDING_SCRATCH

    profile.save()

    # Skills (deduplicated case-insensitively)
    existing_skills = {s.name.strip().lower() for s in user.skills.all()}
    next_sort = (user.skills.order_by("-sort_order").values_list("sort_order", flat=True).first() or 0) + 1
    skills_added = 0
    for skill_name in _parse_skills_list(payload.get("skills")):
        if skill_name.lower() in existing_skills:
            continue
        Skill.objects.create(
            user=user,
            name=skill_name,
            category="Technical",
            sort_order=next_sort,
        )
        existing_skills.add(skill_name.lower())
        next_sort += 1
        skills_added += 1

    # Educations (deduplicated by institution + degree)
    existing_educations = {
        (e.institution.strip().lower(), e.degree.strip().lower())
        for e in user.educations.all()
    }
    educations_added = 0
    for item in payload.get("educations") or []:
        if not isinstance(item, dict):
            continue
        institution = (item.get("institution") or "").strip()[:180]
        degree = (item.get("degree") or "").strip()[:140]
        if not institution or not degree:
            continue
        key = (institution.lower(), degree.lower())
        if key in existing_educations:
            continue
        start_date = _parse_year_date(item.get("start_year")) or _parse_iso_date(item.get("start_date"))
        end_date = _parse_year_date(item.get("end_year")) or _parse_iso_date(item.get("end_date"))
        if start_date and end_date and end_date < start_date:
            end_date = None
        Education.objects.create(
            user=user,
            institution=institution,
            degree=degree,
            field_of_study=(item.get("field_of_study") or "").strip()[:140],
            start_date=start_date,
            end_date=end_date,
            is_current=bool(item.get("is_current", False)) and end_date is None,
            grade=(item.get("grade_or_cgpa") or item.get("grade") or "").strip()[:60],
            description=(item.get("description") or "").strip(),
        )
        existing_educations.add(key)
        educations_added += 1

    # Projects (deduplicated by title)
    existing_projects = {p.title.strip().lower() for p in user.projects.all()}
    projects_added = 0
    for item in payload.get("projects") or []:
        if not isinstance(item, dict):
            continue
        title = (item.get("title") or "").strip()[:180]
        if not title or title.lower() in existing_projects:
            continue
        start_date = _parse_iso_date(item.get("start_date"))
        end_date = None if item.get("is_current") else _parse_iso_date(item.get("end_date"))
        if start_date and end_date and end_date < start_date:
            end_date = None
        project_url = _clean_url(item.get("project_url") or "")
        github_url = _clean_url(item.get("github_url") or "")
        chosen_url = project_url or github_url
        outcomes = (item.get("outcomes") or "").strip()
        if project_url and github_url and github_url != project_url and github_url not in outcomes:
            outcomes = f"{outcomes}\nSource: {github_url}".strip()

        Project.objects.create(
            user=user,
            title=title,
            description=(item.get("description") or "").strip(),
            technologies=(item.get("skills_used") or item.get("technologies") or "").strip()[:255],
            project_url=chosen_url,
            start_date=start_date,
            end_date=end_date,
            outcomes=outcomes,
        )
        existing_projects.add(title.lower())
        projects_added += 1

    # Certifications (optional in BCETHub payload, deduplicated by name)
    existing_certs = {c.name.strip().lower() for c in user.certifications.all()}
    certifications_added = 0
    for item in payload.get("certifications") or []:
        if not isinstance(item, dict):
            continue
        name = (item.get("name") or item.get("title") or "").strip()[:180]
        if not name or name.lower() in existing_certs:
            continue
        issue_date = _parse_iso_date(item.get("issue_date"))
        expiry_date = _parse_iso_date(item.get("expiration_date") or item.get("expiry_date"))
        if issue_date and expiry_date and expiry_date < issue_date:
            expiry_date = None
        Certification.objects.create(
            user=user,
            name=name,
            issuer=(item.get("issuing_organization") or item.get("issuer") or "").strip()[:160],
            issue_date=issue_date,
            expiry_date=expiry_date,
            credential_url=_clean_url(item.get("credential_url") or ""),
        )
        existing_certs.add(name.lower())
        certifications_added += 1

    return {
        "username": bcet_username,
        "full_name": full_name or user.get_full_name() or user.username,
        "skills_added": skills_added,
        "educations_added": educations_added,
        "projects_added": projects_added,
        "certifications_added": certifications_added,
    }
