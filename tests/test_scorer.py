"""Tests for lead scoring."""

import pytest

from models.company import Company, FundingInfo, HiringSignals
from models.contact import Contact, Segment
from processors.scorer import LeadScorer


@pytest.fixture
def scorer_config():
    """Default scorer configuration."""
    return {
        "icp": {
            "industries": ["SaaS", "Technology", "Software"],
            "min_revenue": 1000000,
            "max_revenue": 100000000,
            "min_employees": 50,
            "max_employees": 1000,
            "required_tech": ["Salesforce", "HubSpot", "Marketo"],
        },
        "weights": {
            "industry_match": 30,
            "revenue_fit": 25,
            "employee_fit": 20,
            "tech_match": 25,
        },
        "intent_bonus": {
            "recent_funding": 15,
            "hiring_signals": 10,
            "job_posting_match": 10,
        },
        "segments": {
            "high_touch": 80,
            "standard": 50,
        },
    }


@pytest.fixture
def scorer(scorer_config):
    """Scorer instance."""
    return LeadScorer(scorer_config)


class TestLeadScorer:
    """Tests for ICP scoring and segmentation."""

    def test_perfect_icp_match(self, scorer):
        """Test scoring for a perfect ICP match."""
        company = Company(
            domain="perfect.com",
            name="Perfect Match Inc",
            industry="SaaS",
            revenue=50000000,
            employee_count=500,
            tech_stack=["Salesforce", "HubSpot", "Marketo"],
        )
        contact = Contact(
            first_name="John",
            last_name="Doe",
            email="john@perfect.com",
        )

        scored = scorer.score_lead(contact, company)

        # Should get full points for all ICP criteria
        assert scored.icp_score == 100.0
        assert scored.segment == Segment.HIGH_TOUCH

    def test_no_company_data(self, scorer):
        """Test scoring with no company data."""
        contact = Contact(
            first_name="John",
            last_name="Doe",
            email="john@unknown.com",
        )

        scored = scorer.score_lead(contact, None)

        assert scored.icp_score == 0.0
        assert scored.intent_score == 0.0
        assert scored.total_score == 0.0
        assert scored.segment == Segment.NURTURE

    def test_partial_industry_match(self, scorer):
        """Test partial industry match scoring."""
        company = Company(
            domain="tech.com",
            name="Tech Company",
            industry="Information Technology",  # Partial match to "Technology"
        )
        contact = Contact(first_name="John", last_name="Doe")

        scored = scorer.score_lead(contact, company)

        # Should get some points for partial industry match
        assert scored.icp_score > 0
        assert scored.icp_score < 30  # Less than full industry weight

    def test_revenue_below_minimum(self, scorer):
        """Test scoring when revenue is below ICP minimum."""
        company = Company(
            domain="small.com",
            name="Small Co",
            revenue=500000,  # Below 1M minimum
        )
        contact = Contact(first_name="John", last_name="Doe")

        scored = scorer.score_lead(contact, company)

        # Should get partial credit
        breakdown = scorer.get_score_breakdown(scored, company)
        assert not breakdown["components"]["revenue"]["fit"]

    def test_tech_stack_partial_match(self, scorer):
        """Test partial tech stack matching."""
        company = Company(
            domain="tech.com",
            name="Tech Co",
            tech_stack=["Salesforce", "Slack", "Jira"],  # 1 of 3 required
        )
        contact = Contact(first_name="John", last_name="Doe")

        scored = scorer.score_lead(contact, company)

        # Should get 1/3 of tech_match weight (25 * 1/3 ≈ 8.3)
        assert scored.icp_score > 0
        assert scored.icp_score < 25

    def test_intent_signals_funding(self, scorer):
        """Test intent scoring with funding signals."""
        company = Company(
            domain="funded.com",
            name="Funded Startup",
            funding=FundingInfo(
                total_raised=10000000,
                last_round_amount=5000000,
                last_round_type="Series A",
            ),
        )
        contact = Contact(first_name="John", last_name="Doe")

        scored = scorer.score_lead(contact, company)

        assert scored.intent_score >= 15  # Funding bonus

    def test_intent_signals_hiring(self, scorer):
        """Test intent scoring with hiring signals."""
        company = Company(
            domain="hiring.com",
            name="Growing Co",
            hiring=HiringSignals(
                open_positions=10,
                departments_hiring=["Sales", "Marketing"],
                growth_rate=20,
            ),
        )
        contact = Contact(first_name="John", last_name="Doe")

        scored = scorer.score_lead(contact, company)

        # Should get hiring bonus + job posting match bonus
        assert scored.intent_score >= 20

    def test_segment_high_touch(self, scorer):
        """Test high touch segment assignment."""
        contact = Contact(first_name="John", last_name="Doe")
        contact.icp_score = 70
        contact.intent_score = 15
        contact.total_score = 85

        segment = scorer._assign_segment(85)
        assert segment == Segment.HIGH_TOUCH

    def test_segment_standard(self, scorer):
        """Test standard segment assignment."""
        segment = scorer._assign_segment(65)
        assert segment == Segment.STANDARD

    def test_segment_nurture(self, scorer):
        """Test nurture segment assignment."""
        segment = scorer._assign_segment(30)
        assert segment == Segment.NURTURE

    def test_score_capped_at_100(self, scorer):
        """Test that total score doesn't exceed 100."""
        company = Company(
            domain="perfect.com",
            name="Perfect Match Inc",
            industry="SaaS",
            revenue=50000000,
            employee_count=500,
            tech_stack=["Salesforce", "HubSpot", "Marketo"],
            funding=FundingInfo(last_round_amount=10000000),
            hiring=HiringSignals(
                open_positions=10,
                departments_hiring=["Sales"],
            ),
        )
        contact = Contact(first_name="John", last_name="Doe")

        scored = scorer.score_lead(contact, company)

        # ICP (100) + Intent (35+) should be capped at 100
        assert scored.total_score == 100

    def test_batch_scoring(self, scorer):
        """Test batch scoring."""
        leads = [
            (Contact(first_name="John", last_name="Doe"), None),
            (
                Contact(first_name="Jane", last_name="Smith"),
                Company(domain="tech.com", industry="SaaS"),
            ),
        ]

        scored = scorer.score_batch(leads)

        assert len(scored) == 2
        assert scored[0].total_score == 0  # No company
        assert scored[1].icp_score > 0  # Has matching industry

    def test_score_breakdown(self, scorer):
        """Test detailed score breakdown."""
        company = Company(
            domain="test.com",
            name="Test Co",
            industry="SaaS",
            revenue=50000000,
            employee_count=200,
            tech_stack=["Salesforce"],
            funding=FundingInfo(total_raised=5000000),
            hiring=HiringSignals(open_positions=5),
        )
        contact = Contact(first_name="John", last_name="Doe")
        scored = scorer.score_lead(contact, company)

        breakdown = scorer.get_score_breakdown(scored, company)

        assert "industry" in breakdown["components"]
        assert "revenue" in breakdown["components"]
        assert "employees" in breakdown["components"]
        assert "tech_stack" in breakdown["components"]
        assert "intent" in breakdown["components"]
        assert breakdown["components"]["industry"]["matched"] is True
