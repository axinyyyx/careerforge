import json
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.jobs.models import JobMatch
from apps.jobs.services import run_job_match
from apps.profiles.models import Skill, UserProfile
from apps.resumes.models import Resume

User = get_user_model()


class JobMatcherTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="jobuser", password="Password123!")
        self.other = User.objects.create_user(username="jobother", password="Password123!")
        UserProfile.objects.create(user=self.user, headline="Python Developer", summary="Built Django apps.")
        Skill.objects.create(user=self.user, name="Python")
        Skill.objects.create(user=self.user, name="Django")
        self.resume = Resume.objects.create(
            user=self.user,
            title="Python Resume",
            structured_content={"basics": {"full_name": "Job User", "summary": "Python & Django developer"}, "skills": ["Python", "Django"]},
        )

    def test_job_match_persisted_explainable_and_ownership_protected(self):
        class MockJobAdapter:
            def generate_json(self, prompt, model, timeout):
                return json.dumps(
                    {
                        "match_score": 74,
                        "score_explanation": "Strong Python/Django alignment; missing Docker experience.",
                        "matched_skills": ["Python", "Django"],
                        "partially_matched_skills": ["SQL"],
                        "missing_skills": ["Docker"],
                        "relevant_evidence": ["Built Django apps"],
                        "recommendations": ["Highlight SQLite/database schemas used in your Django project."],
                        "questions_for_user": ["Have you containerized any project with Docker?"],
                    }
                )

        with override_settings(GEMINI_API_KEY="test-key"):
            match = run_job_match(
                user=self.user,
                job_title="Backend Developer",
                company="Acme",
                job_description="Looking for Python, Django, SQL, and Docker skills for backend systems.",
                resume=self.resume,
                provider="gemini",
                model="gemini-3.5-flash",
                adapter_override=MockJobAdapter(),
            )

        self.assertEqual(match.status, JobMatch.STATUS_COMPLETED)
        self.assertEqual(match.score, Decimal("74.00"))
        self.assertIn("Docker", match.gaps["missing_skills"])

        self.client.force_login(self.user)
        detail = self.client.get(reverse("job_match_detail", args=[match.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "74.00/100")
        self.assertContains(detail, "Docker")

        history = self.client.get(reverse("job_match_history"))
        self.assertEqual(history.status_code, 200)
        self.assertContains(history, "Backend Developer")

        # Deleting the resume must NOT delete the JobMatch (SET_NULL)
        self.resume.delete()
        match.refresh_from_db()
        self.assertIsNone(match.resume)

        # Ownership enforcement
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("job_match_detail", args=[match.pk])).status_code, 404)

    def test_job_match_create_page_renders_without_form_error(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("job_match_create"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Compare Against Job Description")
        self.assertContains(resp, "Python Resume")
