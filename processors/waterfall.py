from datetime import datetime
from typing import Optional

from models.company import Company, CompanyEnrichmentResult
from models.contact import Contact, ContactEnrichmentResult

from enrichers.base import BaseEnricher


class WaterfallProcessor:
    """
    Cascade enrichment through multiple providers.
    Tries each provider in order until data is found.
    Merges results from multiple sources when beneficial.
    """

    def __init__(
        self,
        company_enrichers: list[BaseEnricher],
        contact_enrichers: list[BaseEnricher],
        merge_results: bool = True,
    ):
        """
        Initialize the waterfall processor.

        Args:
            company_enrichers: Ordered list of enrichers for company data
            contact_enrichers: Ordered list of enrichers for contact data
            merge_results: If True, merge fields from multiple sources.
                          If False, stop at first successful enrichment.
        """
        self.company_enrichers = company_enrichers
        self.contact_enrichers = contact_enrichers
        self.merge_results = merge_results

    def enrich_company(
        self,
        domain: str,
        required_fields: Optional[list[str]] = None,
    ) -> tuple[Optional[Company], list[CompanyEnrichmentResult]]:
        """
        Enrich company data through the waterfall.

        Args:
            domain: Company domain to enrich
            required_fields: Optional list of fields that must be populated.
                           Will continue trying providers until all required
                           fields are found or all providers exhausted.

        Returns:
            Tuple of (merged Company or None, list of all enrichment results)
        """
        results: list[CompanyEnrichmentResult] = []
        merged_company: Optional[Company] = None
        sources: list[str] = []

        for enricher in self.company_enrichers:
            result = enricher.enrich_company(domain)
            results.append(result)

            if result.success and result.company:
                sources.append(result.source)

                if merged_company is None:
                    merged_company = result.company.model_copy(deep=True)
                elif self.merge_results:
                    merged_company = self._merge_companies(
                        merged_company, result.company
                    )

                # Check if we have all required fields
                if required_fields and merged_company:
                    missing = self._get_missing_fields(merged_company, required_fields)
                    if not missing:
                        break

                # If not merging, stop at first success
                if not self.merge_results:
                    break

        if merged_company:
            merged_company.enrichment_sources = sources
            merged_company.enriched_at = datetime.utcnow()

        return merged_company, results

    def enrich_contact(
        self,
        first_name: str,
        last_name: str,
        domain: str,
        company_name: Optional[str] = None,
        required_fields: Optional[list[str]] = None,
    ) -> tuple[Optional[Contact], list[ContactEnrichmentResult]]:
        """
        Enrich contact data through the waterfall.

        Args:
            first_name: Contact's first name
            last_name: Contact's last name
            domain: Company domain
            company_name: Optional company name for better matching
            required_fields: Optional list of fields that must be populated

        Returns:
            Tuple of (merged Contact or None, list of all enrichment results)
        """
        results: list[ContactEnrichmentResult] = []
        merged_contact: Optional[Contact] = None
        sources: list[str] = []

        for enricher in self.contact_enrichers:
            result = enricher.enrich_contact(
                first_name=first_name,
                last_name=last_name,
                domain=domain,
                company_name=company_name,
            )
            results.append(result)

            if result.success and result.contact:
                sources.append(result.source)

                if merged_contact is None:
                    merged_contact = result.contact.model_copy(deep=True)
                elif self.merge_results:
                    merged_contact = self._merge_contacts(
                        merged_contact, result.contact
                    )

                # Check if we have all required fields
                if required_fields and merged_contact:
                    missing = self._get_missing_fields(merged_contact, required_fields)
                    if not missing:
                        break

                # If not merging, stop at first success
                if not self.merge_results:
                    break

        if merged_contact:
            merged_contact.enrichment_sources = sources
            merged_contact.enriched_at = datetime.utcnow()
            merged_contact.first_name = merged_contact.first_name or first_name
            merged_contact.last_name = merged_contact.last_name or last_name
            merged_contact.company_domain = domain
            merged_contact.company_name = merged_contact.company_name or company_name

        return merged_contact, results

    def _merge_companies(self, base: Company, new: Company) -> Company:
        """
        Merge company data, preferring existing non-null values.
        First non-null value wins for each field.
        """
        merged_data = base.model_dump()

        for field, value in new.model_dump().items():
            # Skip metadata fields
            if field in ("enrichment_sources", "enriched_at"):
                continue

            # Keep existing value if present, otherwise use new value
            if merged_data.get(field) is None and value is not None:
                merged_data[field] = value
            # Special handling for lists - merge unique values
            elif isinstance(merged_data.get(field), list) and isinstance(value, list):
                existing = set(merged_data[field])
                merged_data[field] = list(existing.union(set(value)))

        return Company(**merged_data)

    def _merge_contacts(self, base: Contact, new: Contact) -> Contact:
        """
        Merge contact data, preferring existing non-null values.
        First non-null value wins for each field.
        """
        merged_data = base.model_dump()

        for field, value in new.model_dump().items():
            # Skip metadata and scoring fields
            if field in (
                "enrichment_sources", "enriched_at", "icp_score",
                "intent_score", "total_score", "segment",
                "email_verification_status"
            ):
                continue

            # Keep existing value if present, otherwise use new value
            if merged_data.get(field) is None and value is not None:
                merged_data[field] = value
            # Special handling for lists - merge unique values
            elif isinstance(merged_data.get(field), list) and isinstance(value, list):
                existing = set(merged_data[field])
                merged_data[field] = list(existing.union(set(value)))

        return Contact(**merged_data)

    def _get_missing_fields(
        self, model: Company | Contact, required_fields: list[str]
    ) -> list[str]:
        """Get list of required fields that are still None."""
        missing = []
        for field in required_fields:
            value = getattr(model, field, None)
            if value is None or (isinstance(value, list) and len(value) == 0):
                missing.append(field)
        return missing

    def get_enrichment_summary(
        self,
        company_results: list[CompanyEnrichmentResult],
        contact_results: list[ContactEnrichmentResult],
    ) -> dict:
        """
        Generate a summary of the enrichment process.

        Returns dict with success rates, fields enriched, and provider stats.
        """
        summary = {
            "company": {
                "total_attempts": len(company_results),
                "successful": sum(1 for r in company_results if r.success),
                "providers_used": [r.source for r in company_results if r.success],
                "fields_by_provider": {
                    r.source: r.fields_enriched
                    for r in company_results if r.success
                },
                "errors": [
                    {"provider": r.source, "error": r.error}
                    for r in company_results if not r.success
                ],
            },
            "contact": {
                "total_attempts": len(contact_results),
                "successful": sum(1 for r in contact_results if r.success),
                "providers_used": [r.source for r in contact_results if r.success],
                "fields_by_provider": {
                    r.source: r.fields_enriched
                    for r in contact_results if r.success
                },
                "errors": [
                    {"provider": r.source, "error": r.error}
                    for r in contact_results if not r.success
                ],
            },
        }
        return summary
