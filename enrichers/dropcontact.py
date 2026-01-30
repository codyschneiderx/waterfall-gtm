from typing import Optional

from models.company import Company, CompanyEnrichmentResult
from models.contact import Contact, ContactEnrichmentResult

from .base import BaseEnricher


class DropcontactEnricher(BaseEnricher):
    """
    Dropcontact enrichment provider - GDPR-compliant contact enrichment.
    Specializes in European contacts and verified business emails.
    """

    name = "dropcontact"
    base_url = "https://api.dropcontact.io"

    def _get_headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Access-Token": self.api_key,
        }

    def enrich_company(self, domain: str) -> CompanyEnrichmentResult:
        """
        Dropcontact is primarily a contact enricher.
        Company data is limited.
        """
        try:
            response = self._make_request(
                method="POST",
                endpoint="/batch",
                json_data={
                    "data": [{"website": domain}],
                    "enrich": True,
                },
            )

            # Dropcontact uses async batch processing
            # For simplicity, we'll handle synchronous mode
            if response.get("error"):
                return CompanyEnrichmentResult(
                    success=False,
                    source=self.name,
                    error=response.get("reason", "Unknown error"),
                )

            data = response.get("data", [{}])[0] if response.get("data") else {}

            company = Company(
                domain=domain,
                name=data.get("company"),
            )

            fields_enriched = ["name"] if company.name else []

            return CompanyEnrichmentResult(
                success=bool(company.name),
                company=company if company.name else None,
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
        """
        Enrich contact using Dropcontact's batch API.
        Returns verified professional email addresses.
        """
        try:
            payload = {
                "data": [{
                    "first_name": first_name,
                    "last_name": last_name,
                    "website": domain,
                }],
                "enrich": True,
                "siren": True,  # Include French company registry data
            }

            if company_name:
                payload["data"][0]["company"] = company_name

            response = self._make_request(
                method="POST",
                endpoint="/batch",
                json_data=payload,
            )

            if response.get("error"):
                return ContactEnrichmentResult(
                    success=False,
                    source=self.name,
                    error=response.get("reason", "No contact found"),
                )

            data = response.get("data", [{}])[0] if response.get("data") else {}

            if not data.get("email"):
                return ContactEnrichmentResult(
                    success=False,
                    source=self.name,
                    error="No email found",
                )

            contact = self._create_contact_from_response(data)
            contact.first_name = data.get("first_name", first_name)
            contact.last_name = data.get("last_name", last_name)
            contact.company_domain = domain
            contact.company_name = company_name or data.get("company")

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

    def _create_contact_from_response(self, data: dict) -> Contact:
        """Parse Dropcontact response into Contact model."""
        # Handle multiple emails - prefer the first verified one
        email = None
        if isinstance(data.get("email"), list):
            email = data["email"][0] if data["email"] else None
        else:
            email = data.get("email")

        # Handle phone numbers
        phone = None
        mobile = None
        if data.get("phone"):
            phones = data["phone"] if isinstance(data["phone"], list) else [data["phone"]]
            for p in phones:
                if isinstance(p, dict):
                    if p.get("type") == "mobile":
                        mobile = p.get("number")
                    else:
                        phone = phone or p.get("number")
                else:
                    phone = phone or p

        # Build full name
        first_name = data.get("first_name", "")
        last_name = data.get("last_name", "")
        full_name = f"{first_name} {last_name}".strip()

        return Contact(
            first_name=first_name,
            last_name=last_name,
            full_name=full_name if full_name else None,
            email=email,
            phone=phone,
            mobile=mobile,
            title=data.get("job_title"),
            linkedin_url=data.get("linkedin"),
            city=data.get("city"),
            country=data.get("country"),
        )

    def enrich_batch(
        self,
        contacts: list[dict],
    ) -> list[ContactEnrichmentResult]:
        """
        Enrich multiple contacts in a single batch request.
        More efficient for large volumes.

        Args:
            contacts: List of dicts with first_name, last_name, domain/website

        Returns:
            List of ContactEnrichmentResult
        """
        try:
            # Format data for Dropcontact
            batch_data = []
            for c in contacts:
                entry = {
                    "first_name": c.get("first_name"),
                    "last_name": c.get("last_name"),
                    "website": c.get("domain") or c.get("website"),
                }
                if c.get("company_name"):
                    entry["company"] = c["company_name"]
                batch_data.append(entry)

            response = self._make_request(
                method="POST",
                endpoint="/batch",
                json_data={
                    "data": batch_data,
                    "enrich": True,
                },
            )

            results = []
            response_data = response.get("data", [])

            for i, data in enumerate(response_data):
                if data.get("email"):
                    contact = self._create_contact_from_response(data)
                    contact.company_domain = contacts[i].get("domain") or contacts[i].get("website")
                    contact.company_name = contacts[i].get("company_name")

                    fields_enriched = [
                        field for field in contact.model_fields
                        if getattr(contact, field) is not None
                        and field not in (
                            "company_domain", "company_name", "enrichment_sources",
                            "enriched_at", "icp_score", "intent_score", "total_score",
                            "segment", "email_verification_status"
                        )
                    ]

                    results.append(ContactEnrichmentResult(
                        success=True,
                        contact=contact,
                        source=self.name,
                        fields_enriched=fields_enriched,
                        raw_response=data,
                    ))
                else:
                    results.append(ContactEnrichmentResult(
                        success=False,
                        source=self.name,
                        error="No email found",
                        raw_response=data,
                    ))

            return results

        except Exception as e:
            # Return error for all contacts
            return [
                ContactEnrichmentResult(
                    success=False,
                    source=self.name,
                    error=str(e),
                )
                for _ in contacts
            ]
