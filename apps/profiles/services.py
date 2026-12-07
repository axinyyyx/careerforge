from apps.profiles.models import UserProfile


def get_or_create_user_profile(user) -> UserProfile:
    """Return the user's UserProfile, creating it safely if missing."""
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def compute_profile_completion(user) -> dict:
    """
    Compute non-pressuring profile completion metrics.
    Students/freshers may not have formal experience or certifications,
    so projects or experience satisfy the practical background check.
    """
    profile = get_or_create_user_profile(user)
    has_basics = bool(
        (user.first_name or user.last_name)
        and profile.headline.strip()
        and (profile.phone.strip() or profile.location.strip())
    )
    has_summary = bool(profile.summary.strip())
    edu_count = user.educations.count()
    exp_count = user.experiences.count()
    proj_count = user.projects.count()
    skill_count = user.skills.count()
    cert_count = user.certifications.count()

    checks = [
        {"key": "basics", "label": "Personal details & headline", "done": has_basics, "optional": False},
        {"key": "summary", "label": "Professional summary", "done": has_summary, "optional": False},
        {"key": "education", "label": "Education", "done": edu_count > 0, "optional": False},
        {"key": "skills", "label": "Skills", "done": skill_count > 0, "optional": False},
        {
            "key": "practical",
            "label": "Projects or Work Experience",
            "done": (proj_count > 0 or exp_count > 0),
            "optional": False,
        },
        {"key": "certifications", "label": "Certifications (optional)", "done": cert_count > 0, "optional": True},
    ]

    required_checks = [c for c in checks if not c["optional"]]
    completed_required = sum(1 for c in required_checks if c["done"])
    percent = int(round((completed_required / len(required_checks)) * 100)) if required_checks else 0

    return {
        "percent": percent,
        "completed_count": completed_required,
        "total_required": len(required_checks),
        "checks": checks,
        "counts": {
            "educations": edu_count,
            "experiences": exp_count,
            "projects": proj_count,
            "skills": skill_count,
            "certifications": cert_count,
        },
    }
