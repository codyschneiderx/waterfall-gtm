import base64
from typing import Optional

from models.company import Company, CompanyEnrichmentResult, FundingInfo, HiringSignals
from models.contact import Contact, ContactEnrichmentResult

from .base import BaseEnricher


class ClearbitEnricher(BaseEnricher):
    """Clearbit enrichment provider for company and contact data."""

    name = "clearbit"
    base_url = "https://company.clearbit.com/v2"
    person_url = "https://person.clearbit.com/v2"

    def _get_headers(self) -> dict[str, str]:
        # Clearbit uses Basic auth with API key as username
        auth_string = base64.b64encode(f"{self.api_key}:".encode()).decode()
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Basic {auth_string}",
        }

    def enrich_company(self, domain: str) -> CompanyEnrichmentResult:
        """Enrich company data using Clearbit's Company API."""
        try:
            url = f"{self.base_url}/companies/find"
            response = self.client.get(
                url,
                params={"domain": domain},
            )
            response.raise_for_status()
            data = response.json()

            if not data:
                return CompanyEnrichmentResult(
                    success=False,
                    source=self.name,
                    error="No company data found",
                )

            company = self._create_company_from_response(data)
            fields_enriched = [
                field for field in company.model_fields
                if getattr(company, field) is not None
                and field not in ("domain", "enrichment_sources", "enriched_at")
            ]

            return CompanyEnrichmentResult(
                success=True,
                company=company,
                source=self.name,
                fields_enriched=fields_enriched,
                raw_response=data,
            )

        except Exception as e:
            return CompanyEnrichmentResult(
                success=False,
                source=self.name,
                error=str(e),
            )

    def enrich_contact(
        self,
        first_name: str,
        last_name: str,
        domain: str,
        company_name: Optional[str] = None,
    ) -> ContactEnrichmentResult:
        """
        Enrich contact using Clearbit's Person API.
        Note: Clearbit requires email for person lookup, so this attempts
        to construct likely email patterns.
        """
        try:
            # Try common email patterns
            email_patterns = [
                f"{first_name.lower()}.{last_name.lower()}@{domain}",
                f"{first_name.lower()[0]}{last_name.lower()}@{domain}",
                f"{first_name.lower()}@{domain}",
                f"{first_name.lower()}{last_name.lower()}@{domain}",
            ]

            for email in email_patterns:
                try:
                    url = f"{self.person_url}/people/find"
                    response = self.client.get(
                        url,
                        params={"email": email},
                    )
                    if response.status_code == 200:
                        data = response.json()
                        if data:
                            contact = self._create_contact_from_response(data)
                            contact.email = email
                            contact.company_domain = domain
                            contact.company_name = company_name

                            fields_enriched = [
                                field for field in contact.model_fields
                                if getattr(contact, field) is not None
                                and field not in (
                                    "company_domain", "company_name", "enrichment_sources",
                                    "enriched_at", "icp_score", "intent_score", "total_score",
                                    "segment", "email_verification_status"
                                )
                            ]

                            return ContactEnrichmentResult(
                                success=True,
                                contact=contact,
                                source=self.name,
                                fields_enriched=fields_enriched,
                                raw_response=data,
                            )
                except Exception:
                    continue

            return ContactEnrichmentResult(
                success=False,
                source=self.name,
                error="No contact found with common email patterns",
            )

        except Exception as e:
            return ContactEnrichmentResult(
                success=False,
                source=self.name,
                error=str(e),
            )

    def _create_company_from_response(self, data: dict) -> Company:
        """Parse Clearbit company response into Company model."""
        metrics = data.get("metrics", {})
        geo = data.get("geo", {})

        funding_info = None
        if metrics.get("raised"):
            funding_info = FundingInfo(
                total_raised=metrics.get("raised"),
            )

        hiring_info = None
        if metrics.get("employees"):
            hiring_info = HiringSignals(
                growth_rate=metrics.get("employeesGrowth"),
            )

        return Company(
            domain=data.get("domain", ""),
            name=data.get("name"),
            industry=data.get("category", {}).get("industry"),
            sub_industry=data.get("category", {}).get("subIndustry"),
            employee_count=metrics.get("employees"),
            employee_range=metrics.get("employeesRange"),
            revenue=metrics.get("estimatedAnnualRevenue"),
            founded_year=data.get("foundedYear"),
            headquarters_city=geo.get("city"),
            headquarters_state=geo.get("stateCode"),
            headquarters_country=geo.get("country"),
            address=geo.get("streetAddress"),
            tech_stack=data.get("tech", []),
            linkedin_url=data.get("linkedin", {}).get("handle"),
            twitter_url=data.get("twitter", {}).get("handle"),
            facebook_url=data.get("facebook", {}).get("handle"),
            crunchbase_url=data.get("crunchbase", {}).get("handle"),
            funding=funding_info,
            hiring=hiring_info,
            description=data.get("description"),
            is_b2b=data.get("type") == "B2B",
        )

    def _create_contact_from_response(self, data: dict) -> Contact:
        """Parse Clearbit person response into Contact model."""
        name = data.get("name", {})
        employment = data.get("employment", {})
        geo = data.get("geo", {})

        # Normalize LinkedIn URL
        linkedin_handle = data.get("linkedin", {}).get("handle")
        linkedin_url = f"https://linkedin.com/in/{linkedin_handle}" if linkedin_handle else None

        return Contact(
            first_name=name.get("givenName"),
            last_name=name.get("familyName"),
            full_name=name.get("fullName"),
            title=employment.get("title"),
            seniority=employment.get("seniority"),
            linkedin_url=linkedin_url,
            twitter_url=data.get("twitter", {}).get("handle"),
            city=geo.get("city"),
            state=geo.get("stateCode"),
            country=geo.get("country"),
        )
