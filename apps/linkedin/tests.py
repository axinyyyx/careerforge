import json
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.linkedin.models import LinkedInAnalysis, LinkedInProfile
from apps.linkedin.services import run_linkedin_analysis
from apps.profiles.models import UserProfile

User = get_user_model()


class LinkedInOptimizerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="liuser", password="Password123!")
        self.other = User.objects.create_user(username="liother", password="Password123!")
        UserProfile.objects.create(user=self.user, headline="CS Student", summary="Built Django tools.")

    def test_manual_save_and_pdf_import(self):
        import pymupdf

        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("linkedin_profile"),
            {
                "action": "save_profile",
                "target_role": "Backend Intern",
                "headline": "CS Student | Python",
                "about": "Learning web engineering with Django.",
                "experience_lines": "Intern at LocalLab",
                "projects_lines": "Built TaskTracker",
                "education_lines": "B.Tech CS",
                "skills_csv": "Python, Django",
            },
        )
        self.assertRedirects(resp, reverse("linkedin_profile"))
        li = LinkedInProfile.objects.get(user=self.user)
        self.assertEqual(li.target_role, "Backend Intern")

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "LinkedIn Exported Profile\nExperience: Software Intern at Acme.")
        pdf_bytes = doc.tobytes()
        doc.close()

        import_resp = self.client.post(
            reverse("linkedin_import"),
            {
                "target_role": "Software Engineer",
                "pdf_file": SimpleUploadedFile("Profile.pdf", pdf_bytes, content_type="application/pdf"),
            },
        )
        self.assertRedirects(import_resp, reverse("linkedin_profile"))
        li.refresh_from_db()
        self.assertEqual(li.source_type, LinkedInProfile.SOURCE_PDF)
        self.assertIn("Software Intern", li.raw_imported_text)

    def test_linkedin_analysis_persistence_and_ownership(self):
        li = LinkedInProfile.objects.create(
            user=self.user,
            target_role="Python Developer",
            headline="CS Grad",
            about="Built Django apps.",
        )

        class MockLIAdapter:
            def generate_json(self, prompt, model, timeout):
                return json.dumps(
                    {
                        "profile_score": 82,
                        "headline_options": ["Python & Django Developer | CS Graduate"],
                        "about_rewrite": "CS graduate experienced in building Django applications.",
                        "experience_rewrites": ["Developed server-rendered web features using Django."],
                        "project_rewrites": ["Built TaskTracker with SQLite persistence."],
                        "skill_recommendations": ["Django", "SQL"],
                        "keyword_suggestions": ["Python", "Web Development"],
                        "questions_for_user": ["What scale or tests did your project cover?"],
                    }
                )

        with override_settings(GEMINI_API_KEY="test-key"):
            analysis = run_linkedin_analysis(
                user=self.user,
                li_profile=li,
                provider="gemini",
                model="gemini-3.5-flash",
                adapter_override=MockLIAdapter(),
            )
        self.assertEqual(analysis.status, LinkedInAnalysis.STATUS_COMPLETED)

        self.client.force_login(self.user)
        detail = self.client.get(reverse("linkedin_analysis_detail", args=[analysis.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Python &amp; Django Developer")

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("linkedin_analysis_detail", args=[analysis.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("linkedin_analyze", args=[li.pk])).status_code, 404)
