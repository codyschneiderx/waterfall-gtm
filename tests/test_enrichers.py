"""Tests for enricher implementations."""

import pytest
from unittest.mock import MagicMock, patch

from enrichers import ApolloEnricher, HunterEnricher, ZeroBounceEnricher
from models.contact import EmailVerificationStatus


class TestApolloEnricher:
    """Tests for Apollo enricher."""

    def test_enrich_company_success(self):
        """Test successful company enrichment."""
        enricher = ApolloEnricher(api_key="test_key")

        mock_response = {
            "organization": {
                "name": "Acme Inc",
                "primary_domain": "acme.com",
                "industry": "Technology",
                "estimated_num_employees": 500,
                "annual_revenue": 50000000,
                "city": "San Francisco",
                "state": "CA",
                "country": "United States",
                "technologies": ["Salesforce", "HubSpot"],
            }
        }

        with patch.object(enricher, "_make_request", return_value=mock_response):
            result = enricher.enrich_company("acme.com")

        assert result.success is True
        assert result.company is not None
        assert result.company.name == "Acme Inc"
        assert result.company.domain == "acme.com"
        assert result.company.industry == "Technology"
        assert result.company.employee_count == 500
        assert "Salesforce" in result.company.tech_stack
        assert result.source == "apollo"

    def test_enrich_company_not_found(self):
        """Test company not found."""
        enricher = ApolloEnricher(api_key="test_key")

        mock_response = {"organization": None}

        with patch.object(enricher, "_make_request", return_value=mock_response):
            result = enricher.enrich_company("unknown.com")

        assert result.success is False
        assert result.company is None
        assert "No organization data found" in result.error

    def test_enrich_contact_success(self):
        """Test successful contact enrichment."""
        enricher = ApolloEnricher(api_key="test_key")

        mock_response = {
            "person": {
                "first_name": "John",
                "last_name": "Doe",
                "name": "John Doe",
                "email": "john@acme.com",
                "title": "VP of Sales",
                "seniority": "VP",
                "department": "Sales",
                "linkedin_url": "https://linkedin.com/in/johndoe",
            }
        }

        with patch.object(enricher, "_make_request", return_value=mock_response):
            result = enricher.enrich_contact("John", "Doe", "acme.com")

        assert result.success is True
        assert result.contact is not None
        assert result.contact.first_name == "John"
        assert result.contact.email == "john@acme.com"
        assert result.contact.title == "VP of Sales"
        assert result.source == "apollo"


class TestHunterEnricher:
    """Tests for Hunter enricher."""

    def test_enrich_contact_success(self):
        """Test successful email finding."""
        enricher = HunterEnricher(api_key="test_key")

        mock_response = {
            "data": {
                "email": "john@acme.com",
                "position": "Sales Manager",
                "sources": [
                    {"uri": "https://linkedin.com/in/johndoe"},
                ],
            }
        }

        with patch.object(enricher, "_make_request", return_value=mock_response):
            result = enricher.enrich_contact("John", "Doe", "acme.com")

        assert result.success is True
        assert result.contact.email == "john@acme.com"
        assert result.contact.title == "Sales Manager"
        assert "email" in result.fields_enriched

    def test_enrich_contact_not_found(self):
        """Test email not found."""
        enricher = HunterEnricher(api_key="test_key")

        mock_response = {"data": {}}

        with patch.object(enricher, "_make_request", return_value=mock_response):
            result = enricher.enrich_contact("Unknown", "Person", "unknown.com")

        assert result.success is False
        assert "No email found" in result.error


class TestZeroBounceEnricher:
    """Tests for ZeroBounce email verification."""

    def test_verify_email_valid(self):
        """Test valid email verification."""
        enricher = ZeroBounceEnricher(api_key="test_key")

        mock_response = {
            "status": "valid",
            "sub_status": "",
            "email": "john@acme.com",
            "mx_found": True,
        }

        with patch.object(enricher, "_make_request", return_value=mock_response):
            result = enricher.verify_email("john@acme.com")

        assert result["status"] == "valid"
        assert result["email"] == "john@acme.com"

    def test_verify_email_invalid(self):
        """Test invalid email verification."""
        enricher = ZeroBounceEnricher(api_key="test_key")

        mock_response = {
            "status": "invalid",
            "sub_status": "mailbox_not_found",
            "email": "fake@acme.com",
        }

        with patch.object(enricher, "_make_request", return_value=mock_response):
            result = enricher.verify_email("fake@acme.com")

        assert result["status"] == "invalid"

    def test_map_status_to_enum(self):
        """Test status mapping."""
        assert ZeroBounceEnricher.map_status_to_enum("valid") == EmailVerificationStatus.VALID
        assert ZeroBounceEnricher.map_status_to_enum("invalid") == EmailVerificationStatus.INVALID
        assert ZeroBounceEnricher.map_status_to_enum("catch-all") == EmailVerificationStatus.CATCH_ALL
        assert ZeroBounceEnricher.map_status_to_enum("unknown") == EmailVerificationStatus.UNKNOWN
        assert ZeroBounceEnricher.map_status_to_enum("spamtrap") == EmailVerificationStatus.SPAMTRAP
