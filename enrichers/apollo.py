from typing import Optional

from models.company import Company, CompanyEnrichmentResult, FundingInfo, HiringSignals
from models.contact import Contact, ContactEnrichmentResult

from .base import BaseEnricher


class ApolloEnricher(BaseEnricher):
    """Apollo.io enrichment provider for company and contact data."""

    name = "apollo"
    base_url = "https://api.apollo.io/v1"

    def _get_headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Api-Key": self.api_key,
        }

    def enrich_company(self, domain: str) -> CompanyEnrichmentResult:
        """Enrich company data using Apollo's organization endpoint."""
        try:
            response = self._make_request(
                method="POST",
                endpoint="/organizations/enrich",
                json_data={"domain": domain},
            )

            org = response.get("organization", {})
            if not org:
                return CompanyEnrichmentResult(
                    success=False,
                    source=self.name,
                    error="No organization data found",
                )

            company = self._create_company_from_response(org)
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
                raw_response=response,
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
        """Enrich contact data using Apollo's people endpoint."""
        try:
            # First, search for the person
            search_params = {
                "first_name": first_name,
                "last_name": last_name,
                "organization_domains": [domain],
            }
            if company_name:
                search_params["organization_name"] = company_name

            response = self._make_request(
                method="POST",
                endpoint="/people/match",
                json_data=search_params,
            )

            person = response.get("person", {})
            if not person:
                return ContactEnrichmentResult(
                    success=False,
                    source=self.name,
                    error="No contact found",
                )

            contact = self._create_contact_from_response(person)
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
                raw_response=response,
            )

        except Exception as e:
            return ContactEnrichmentResult(
                success=False,
                source=self.name,
                error=str(e),
            )

    def _create_company_from_response(self, data: dict) -> Company:
        """Parse Apollo organization response into Company model."""
        funding_info = None
        if data.get("total_funding") or data.get("latest_funding_round_date"):
            funding_info = FundingInfo(
                total_raised=data.get("total_funding"),
                last_round_type=data.get("latest_funding_stage"),
                last_round_amount=data.get("latest_funding_round_amount"),
            )

        hiring_info = None
        if data.get("estimated_num_employees"):
            hiring_info = HiringSignals(
                open_positions=data.get("num_open_jobs", 0),
                departments_hiring=data.get("departments_hiring", []),
            )

        return Company(
            domain=data.get("primary_domain", data.get("domain", "")),
            name=data.get("name"),
            industry=data.get("industry"),
            sub_industry=data.get("sub_industry"),
            employee_count=data.get("estimated_num_employees"),
            employee_range=data.get("employee_range"),
            revenue=data.get("annual_revenue"),
            revenue_range=data.get("annual_revenue_printed"),
            founded_year=data.get("founded_year"),
            headquarters_city=data.get("city"),
            headquarters_state=data.get("state"),
            headquarters_country=data.get("country"),
            address=data.get("raw_address"),
            tech_stack=data.get("technologies", []),
            linkedin_url=data.get("linkedin_url"),
            twitter_url=data.get("twitter_url"),
            facebook_url=data.get("facebook_url"),
            crunchbase_url=data.get("crunchbase_url"),
            funding=funding_info,
            hiring=hiring_info,
            description=data.get("long_description"),
            short_description=data.get("short_description"),
            is_public=data.get("publicly_traded_exchange") is not None,
            stock_symbol=data.get("publicly_traded_symbol"),
        )

    def _create_contact_from_response(self, data: dict) -> Contact:
        """Parse Apollo person response into Contact model."""
        return Contact(
            first_name=data.get("first_name"),
            last_name=data.get("last_name"),
            full_name=data.get("name"),
            email=data.get("email"),
            phone=data.get("phone_numbers", [{}])[0].get("sanitized_number")
            if data.get("phone_numbers") else None,
            mobile=next(
                (p.get("sanitized_number") for p in data.get("phone_numbers", [])
                 if p.get("type") == "mobile"),
                None
            ),
            title=data.get("title"),
            seniority=data.get("seniority"),
            department=data.get("department"),
            linkedin_url=data.get("linkedin_url"),
            twitter_url=data.get("twitter_url"),
            city=data.get("city"),
            state=data.get("state"),
            country=data.get("country"),
        )
