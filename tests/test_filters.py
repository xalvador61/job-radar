from __future__ import annotations

import unittest
from pathlib import Path

from src.config_loader import load_profiles
from src.filters import evaluate_job_for_profile, infer_workmode
from src.main import deduplicate_jobs
from src.models import Job


class TestJobRadarFilters(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        profiles = load_profiles(Path(__file__).resolve().parent.parent / "profiles", only_id="personal")
        assert len(profiles) == 1
        cls.profile = profiles[0]

    def test_bucharest_it_support_junior_mid_matches(self) -> None:
        job = Job(
            title="Technical Support Specialist Level 1",
            company="Onapsis",
            location="Bucharest, Romania",
            url="https://example.com/1",
            source="greenhouse:onapsis",
            workmode="hybrid",
            description="Troubleshooting Linux and Windows tickets in ServiceNow.",
        )
        res = evaluate_job_for_profile(job, self.profile)
        self.assertTrue(res.matched)
        self.assertEqual(res.role_group_id, "it_support")
        self.assertGreaterEqual(res.score, 70)

    def test_it_support_senior_is_excluded(self) -> None:
        job = Job(
            title="Senior IT Support Engineer",
            company="BigCorp",
            location="Bucharest, Romania",
            url="https://example.com/2",
            source="peviitor.ro",
            workmode="on-site",
        )
        res = evaluate_job_for_profile(job, self.profile)
        self.assertFalse(res.matched)

    def test_datacenter_senior_is_allowed(self) -> None:
        job = Job(
            title="Senior Data Center Technician",
            company="Equinix",
            location="București, Romania",
            url="https://example.com/3",
            source="greenhouse:equinix",
            workmode="on-site",
            description="Rack and stack, fiber cabling, Linux servers, hardware diagnostics.",
        )
        res = evaluate_job_for_profile(job, self.profile)
        self.assertTrue(res.matched)
        self.assertEqual(res.role_group_id, "datacenter")
        self.assertGreaterEqual(res.score, 90)

    def test_spanish_bonus_detected_and_boosted(self) -> None:
        job = Job(
            title="Service Desk Specialist with Spanish",
            company="SOTI",
            location="Bucharest, Romania",
            url="https://example.com/4",
            source="workday:soti",
            workmode="hybrid",
            description="Bilingual English and Spanish technical support.",
        )
        res = evaluate_job_for_profile(job, self.profile)
        self.assertTrue(res.matched)
        self.assertTrue(any("Spaniola" in b for b in res.badges))
        self.assertGreaterEqual(res.score, 85)

    def test_german_and_dutch_excluded_in_title_and_requirements(self) -> None:
        german_title = Job(
            title="Technical Support Specialist (German Speaking)",
            company="SOTI",
            location="Bucharest, Romania",
            url="https://example.com/5",
            source="workday:soti",
        )
        dutch_desc = Job(
            title="IT Support Analyst",
            company="EuroDesk",
            location="Bucharest, Romania",
            url="https://example.com/6",
            source="peviitor.ro",
            description="Fluent Dutch required for supporting Benelux customers.",
        )
        romanian_french = Job(
            title="Suport Tehnic IT cu Franceză",
            company="Telecom RO",
            location="București",
            url="https://example.com/7",
            source="peviitor.ro",
        )
        self.assertFalse(evaluate_job_for_profile(german_title, self.profile).matched)
        self.assertFalse(evaluate_job_for_profile(dutch_desc, self.profile).matched)
        self.assertFalse(evaluate_job_for_profile(romanian_french, self.profile).matched)

    def test_company_headquarters_in_germany_not_falsely_excluded(self) -> None:
        job = Job(
            title="IT Support Specialist",
            company="IONOS",
            location="Bucharest, Romania",
            url="https://example.com/8",
            source="greenhouse:ionos2",
            description="We are a European cloud company with headquarters in Germany and an office in Bucharest. English is our working language.",
        )
        res = evaluate_job_for_profile(job, self.profile)
        self.assertTrue(res.matched)

    def test_other_romanian_city_onsite_rejected_but_remote_accepted(self) -> None:
        cluj_onsite = Job(
            title="IT Support Technician",
            company="LocalTech",
            location="Cluj-Napoca",
            url="https://example.com/9",
            source="devjob.ro",
            workmode="on-site",
        )
        ro_remote = Job(
            title="IT Support Technician",
            company="LocalTech",
            location="Romania",
            url="https://example.com/10",
            source="devjob.ro",
            workmode="remote",
        )
        us_remote = Job(
            title="IT Support Technician",
            company="USCorp",
            location="Remote - United States",
            url="https://example.com/11",
            source="remotive.com",
            workmode="remote",
        )
        self.assertFalse(evaluate_job_for_profile(cluj_onsite, self.profile).matched)
        self.assertTrue(evaluate_job_for_profile(ro_remote, self.profile).matched)
        self.assertFalse(evaluate_job_for_profile(us_remote, self.profile).matched)

    def test_cross_source_deduplication_prefers_direct_ats_url(self) -> None:
        j1 = Job(
            title="Technical Support Engineer",
            company="BITDEFENDER SRL",
            location="Bucuresti",
            url="https://peviitor.ro/redirect/123",
            source="peviitor.ro",
        )
        j2 = Job(
            title="Technical Support Engineer",
            company="Bitdefender",
            location="Bucharest, Romania",
            url="https://job-boards.eu.greenhouse.io/scbitdefendersrl/jobs/5036847101?utm_source=test",
            source="greenhouse:scbitdefendersrl",
            description="Full technical support description.",
        )
        deduped = deduplicate_jobs([j1, j2])
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0].url, "https://job-boards.eu.greenhouse.io/scbitdefendersrl/jobs/5036847101")
        self.assertEqual(set(deduped[0].sources), {"peviitor.ro", "greenhouse:scbitdefendersrl"})

    def test_home_based_inferred_as_remote(self) -> None:
        job = Job(
            title="Cloud Support Engineer",
            company="Canonical",
            location="Home based - Worldwide",
            url="https://example.com/12",
            source="greenhouse:canonical",
        )
        self.assertEqual(infer_workmode(job), "remote")


if __name__ == "__main__":
    unittest.main()
