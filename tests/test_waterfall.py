"""Tests for waterfall processor."""

import pytest
from unittest.mock import MagicMock

from models.company import Company, CompanyEnrichmentResult
from models.contact import Contact, ContactEnrichmentResult
from processors.waterfall import WaterfallProcessor


class MockEnricher:
    """Mock enricher for testing."""

    def __init__(self, name: str, company_data: dict = None, contact_data: dict = None):
        self.name = name
        self._company_data = company_data
        self._contact_data = contact_data

    def enrich_company(self, domain: str) -> CompanyEnrichmentResult:
        if self._company_data:
            company = Company(domain=domain, **self._company_data)
            return CompanyEnrichmentResult(
                success=True,
                company=company,
                source=self.name,
                fields_enriched=list(self._company_data.keys()),
            )
        return CompanyEnrichmentResult(
            success=False,
            source=self.name,
            error="No data found",
        )

    def enrich_contact(self, first_name, last_name, domain, company_name=None):
        if self._contact_data:
            contact = Contact(
                first_name=first_name,
                last_name=last_name,
                company_domain=domain,
                **self._contact_data,
            )
            return ContactEnrichmentResult(
                success=True,
                contact=contact,
                source=self.name,
                fields_enriched=list(self._contact_data.keys()),
            )
        return ContactEnrichmentResult(
            success=False,
            source=self.name,
            error="No data found",
        )


class TestWaterfallProcessor:
    """Tests for waterfall cascade logic."""

    def test_company_enrichment_first_provider_succeeds(self):
        """Test that first successful provider's data is used."""
        enrichers = [
            MockEnricher("apollo", company_data={"name": "Acme", "industry": "Tech"}),
            MockEnricher("clearbit", company_data={"name": "Acme Inc", "employee_count": 100}),
        ]

        processor = WaterfallProcessor(
            company_enrichers=enrichers,
            contact_enrichers=[],
            merge_results=False,
        )

        company, results = processor.enrich_company("acme.com")

        assert company is not None
        assert company.name == "Acme"
        assert company.industry == "Tech"
        assert len(results) == 1  # Stopped at first success

    def test_company_enrichment_with_merge(self):
        """Test that results are merged from multiple providers."""
        enrichers = [
            MockEnricher("apollo", company_data={"name": "Acme", "industry": "Tech"}),
            MockEnricher("clearbit", company_data={"employee_count": 100, "revenue": 5000000}),
        ]

        processor = WaterfallProcessor(
            company_enrichers=enrichers,
            contact_enrichers=[],
            merge_results=True,
        )

        company, results = processor.enrich_company("acme.com")

        assert company is not None
        assert company.name == "Acme"  # From Apollo
        assert company.industry == "Tech"  # From Apollo
        assert company.employee_count == 100  # From Clearbit
        assert company.revenue == 5000000  # From Clearbit
        assert "apollo" in company.enrichment_sources
        assert "clearbit" in company.enrichment_sources

    def test_company_enrichment_fallback(self):
        """Test fallback to second provider when first fails."""
        enrichers = [
            MockEnricher("apollo"),  # No data
            MockEnricher("clearbit", company_data={"name": "Acme"}),
        ]

        processor = WaterfallProcessor(
            company_enrichers=enrichers,
            contact_enrichers=[],
            merge_results=False,
        )

        company, results = processor.enrich_company("acme.com")

        assert company is not None
        assert company.name == "Acme"
        assert results[0].success is False
        assert results[1].success is True

    def test_contact_enrichment_merge(self):
        """Test contact enrichment with merge."""
        enrichers = [
            MockEnricher("apollo", contact_data={"email": "john@acme.com", "title": "VP Sales"}),
            MockEnricher("hunter", contact_data={"phone": "555-1234", "linkedin_url": "https://linkedin.com/in/john"}),
        ]

        processor = WaterfallProcessor(
            company_enrichers=[],
            contact_enrichers=enrichers,
            merge_results=True,
        )

        contact, results = processor.enrich_contact("John", "Doe", "acme.com")

        assert contact is not None
        assert contact.email == "john@acme.com"  # From Apollo
        assert contact.title == "VP Sales"  # From Apollo
        assert contact.phone == "555-1234"  # From Hunter
        assert contact.linkedin_url == "https://linkedin.com/in/john"  # From Hunter

    def test_all_providers_fail(self):
        """Test when all providers fail."""
        enrichers = [
            MockEnricher("apollo"),
            MockEnricher("clearbit"),
        ]

        processor = WaterfallProcessor(
            company_enrichers=enrichers,
            contact_enrichers=[],
            merge_results=True,
        )

        company, results = processor.enrich_company("unknown.com")

        assert company is None
        assert all(not r.success for r in results)

    def test_required_fields_stops_early(self):
        """Test that enrichment stops when required fields are found."""
        enrichers = [
            MockEnricher("apollo", company_data={"name": "Acme", "industry": "Tech"}),
            MockEnricher("clearbit", company_data={"employee_count": 100}),
            MockEnricher("zoominfo", company_data={"revenue": 5000000}),
        ]

        processor = WaterfallProcessor(
            company_enrichers=enrichers,
            contact_enrichers=[],
            merge_results=True,
        )

        company, results = processor.enrich_company(
            "acme.com",
            required_fields=["name", "industry"],
        )

        assert company is not None
        assert company.name == "Acme"
        assert company.industry == "Tech"
        # Should stop after Apollo since required fields are satisfied
        assert len(results) == 1

    def test_enrichment_summary(self):
        """Test summary generation."""
        company_results = [
            CompanyEnrichmentResult(
                success=True,
                source="apollo",
                company=Company(domain="acme.com", name="Acme"),
                fields_enriched=["name"],
            ),
            CompanyEnrichmentResult(
                success=False,
                source="clearbit",
                error="API error",
            ),
        ]
        contact_results = [
            ContactEnrichmentResult(
                success=True,
                source="apollo",
                contact=Contact(email="test@acme.com"),
                fields_enriched=["email"],
            ),
        ]

        processor = WaterfallProcessor([], [])
        summary = processor.get_enrichment_summary(company_results, contact_results)

        assert summary["company"]["successful"] == 1
        assert summary["company"]["total_attempts"] == 2
        assert "apollo" in summary["company"]["providers_used"]
        assert len(summary["company"]["errors"]) == 1
        assert summary["contact"]["successful"] == 1
