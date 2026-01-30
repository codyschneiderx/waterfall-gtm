from typing import Optional

from hubspot import HubSpot
from hubspot.crm.companies import SimplePublicObjectInput as CompanyInput
from hubspot.crm.contacts import SimplePublicObjectInput as ContactInput

from models.company import Company
from models.contact import Contact


class HubSpotIntegration:
    """
    HubSpot CRM integration for syncing enriched leads.
    Creates/updates contacts and companies with custom properties.
    """

    def __init__(self, api_key: str, config: Optional[dict] = None):
        """
        Initialize HubSpot client.

        Args:
            api_key: HubSpot private app access token
            config: Optional configuration for custom properties
        """
        self.client = HubSpot(access_token=api_key)
        self.config = config or {}
        self._ensure_custom_properties()

    def _ensure_custom_properties(self) -> None:
        """
        Ensure required custom properties exist in HubSpot.
        Creates them if they don't exist.
        """
        contact_properties = self.config.get("custom_properties", {}).get("contact", [])
        company_properties = self.config.get("custom_properties", {}).get("company", [])

        # Define property schemas
        contact_property_definitions = {
            "enrichment_score": {
                "name": "enrichment_score",
                "label": "Enrichment Score",
                "type": "number",
                "fieldType": "number",
                "groupName": "contactinformation",
                "description": "Lead score from enrichment system (0-100)",
            },
            "enrichment_segment": {
                "name": "enrichment_segment",
                "label": "Enrichment Segment",
                "type": "enumeration",
                "fieldType": "select",
                "groupName": "contactinformation",
                "description": "Lead segment from enrichment",
                "options": [
                    {"label": "High Touch", "value": "high_touch"},
                    {"label": "Standard", "value": "standard"},
                    {"label": "Nurture", "value": "nurture"},
                ],
            },
            "enrichment_source": {
                "name": "enrichment_source",
                "label": "Enrichment Source",
                "type": "string",
                "fieldType": "text",
                "groupName": "contactinformation",
                "description": "Data providers used for enrichment",
            },
            "ai_icebreaker": {
                "name": "ai_icebreaker",
                "label": "AI Icebreaker",
                "type": "string",
                "fieldType": "textarea",
                "groupName": "contactinformation",
                "description": "AI-generated personalized icebreaker",
            },
            "linkedin_url": {
                "name": "linkedin_url",
                "label": "LinkedIn URL",
                "type": "string",
                "fieldType": "text",
                "groupName": "contactinformation",
                "description": "LinkedIn profile URL",
            },
            "verified_email": {
                "name": "verified_email",
                "label": "Email Verified",
                "type": "enumeration",
                "fieldType": "select",
                "groupName": "contactinformation",
                "description": "Email verification status",
                "options": [
                    {"label": "Valid", "value": "valid"},
                    {"label": "Invalid", "value": "invalid"},
                    {"label": "Catch All", "value": "catch_all"},
                    {"label": "Unknown", "value": "unknown"},
                    {"label": "Unverified", "value": "unverified"},
                ],
            },
        }

        company_property_definitions = {
            "enrichment_source": {
                "name": "enrichment_source",
                "label": "Enrichment Source",
                "type": "string",
                "fieldType": "text",
                "groupName": "companyinformation",
                "description": "Data providers used for enrichment",
            },
            "tech_stack": {
                "name": "tech_stack",
                "label": "Tech Stack",
                "type": "string",
                "fieldType": "textarea",
                "groupName": "companyinformation",
                "description": "Technologies used by the company",
            },
            "funding_stage": {
                "name": "funding_stage",
                "label": "Funding Stage",
                "type": "string",
                "fieldType": "text",
                "groupName": "companyinformation",
                "description": "Latest funding round type",
            },
            "employee_count_range": {
                "name": "employee_count_range",
                "label": "Employee Count Range",
                "type": "string",
                "fieldType": "text",
                "groupName": "companyinformation",
                "description": "Employee count range",
            },
        }

        # Create contact properties
        for prop_name in contact_properties:
            if prop_name in contact_property_definitions:
                self._create_property_if_not_exists(
                    "contacts",
                    contact_property_definitions[prop_name],
                )

        # Create company properties
        for prop_name in company_properties:
            if prop_name in company_property_definitions:
                self._create_property_if_not_exists(
                    "companies",
                    company_property_definitions[prop_name],
                )

    def _create_property_if_not_exists(
        self,
        object_type: str,
        property_def: dict,
    ) -> None:
        """Create a custom property if it doesn't already exist."""
        try:
            if object_type == "contacts":
                self.client.crm.properties.core_api.get_by_name(
                    object_type="contacts",
                    property_name=property_def["name"],
                )
            else:
                self.client.crm.properties.core_api.get_by_name(
                    object_type="companies",
                    property_name=property_def["name"],
                )
        except Exception:
            # Property doesn't exist, create it
            try:
                from hubspot.crm.properties import PropertyCreate

                property_create = PropertyCreate(**property_def)
                if object_type == "contacts":
                    self.client.crm.properties.core_api.create(
                        object_type="contacts",
                        property_create=property_create,
                    )
                else:
                    self.client.crm.properties.core_api.create(
                        object_type="companies",
                        property_create=property_create,
                    )
            except Exception:
                # Property might already exist or other error
                pass

    def sync_contact(
        self,
        contact: Contact,
        company_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Create or update a contact in HubSpot.

        Args:
            contact: Enriched contact to sync
            company_id: Optional HubSpot company ID to associate

        Returns:
            HubSpot contact ID if successful, None otherwise
        """
        if not contact.email:
            return None

        properties = self._contact_to_properties(contact)

        try:
            # Search for existing contact by email
            existing = self._find_contact_by_email(contact.email)

            if existing:
                # Update existing contact
                contact_input = ContactInput(properties=properties)
                result = self.client.crm.contacts.basic_api.update(
                    contact_id=existing,
                    simple_public_object_input=contact_input,
                )
                contact_id = result.id
            else:
                # Create new contact
                contact_input = ContactInput(properties=properties)
                result = self.client.crm.contacts.basic_api.create(
                    simple_public_object_input=contact_input,
                )
                contact_id = result.id

            # Associate with company if provided
            if company_id:
                self._associate_contact_to_company(contact_id, company_id)

            contact.hubspot_contact_id = contact_id
            return contact_id

        except Exception as e:
            print(f"Error syncing contact {contact.email}: {e}")
            return None

    def sync_company(self, company: Company) -> Optional[str]:
        """
        Create or update a company in HubSpot.

        Args:
            company: Enriched company to sync

        Returns:
            HubSpot company ID if successful, None otherwise
        """
        if not company.domain:
            return None

        properties = self._company_to_properties(company)

        try:
            # Search for existing company by domain
            existing = self._find_company_by_domain(company.domain)

            if existing:
                # Update existing company
                company_input = CompanyInput(properties=properties)
                result = self.client.crm.companies.basic_api.update(
                    company_id=existing,
                    simple_public_object_input=company_input,
                )
                return result.id
            else:
                # Create new company
                company_input = CompanyInput(properties=properties)
                result = self.client.crm.companies.basic_api.create(
                    simple_public_object_input=company_input,
                )
                return result.id

        except Exception as e:
            print(f"Error syncing company {company.domain}: {e}")
            return None

    def sync_lead(
        self,
        contact: Contact,
        company: Optional[Company] = None,
    ) -> tuple[Optional[str], Optional[str]]:
        """
        Sync both contact and company, associating them.

        Args:
            contact: Enriched contact
            company: Optional enriched company

        Returns:
            Tuple of (contact_id, company_id)
        """
        company_id = None
        if company:
            company_id = self.sync_company(company)

        contact_id = self.sync_contact(contact, company_id)

        return contact_id, company_id

    def _contact_to_properties(self, contact: Contact) -> dict:
        """Convert Contact model to HubSpot properties dict."""
        props = {}

        # Standard HubSpot properties
        if contact.email:
            props["email"] = contact.email
        if contact.first_name:
            props["firstname"] = contact.first_name
        if contact.last_name:
            props["lastname"] = contact.last_name
        if contact.phone:
            props["phone"] = contact.phone
        if contact.mobile:
            props["mobilephone"] = contact.mobile
        if contact.title:
            props["jobtitle"] = contact.title
        if contact.city:
            props["city"] = contact.city
        if contact.state:
            props["state"] = contact.state
        if contact.country:
            props["country"] = contact.country

        # Custom properties
        props["enrichment_score"] = str(int(contact.total_score))
        props["enrichment_segment"] = contact.segment.value
        props["enrichment_source"] = ", ".join(contact.enrichment_sources)

        if contact.ai_icebreaker:
            props["ai_icebreaker"] = contact.ai_icebreaker
        if contact.linkedin_url:
            props["linkedin_url"] = contact.linkedin_url
        if contact.email_verification_status:
            props["verified_email"] = contact.email_verification_status.value

        return props

    def _company_to_properties(self, company: Company) -> dict:
        """Convert Company model to HubSpot properties dict."""
        props = {}

        # Standard HubSpot properties
        if company.name:
            props["name"] = company.name
        if company.domain:
            props["domain"] = company.domain
        if company.industry:
            props["industry"] = company.industry
        if company.description:
            props["description"] = company.description[:65535]  # HubSpot limit
        if company.employee_count:
            props["numberofemployees"] = str(company.employee_count)
        if company.revenue:
            props["annualrevenue"] = str(int(company.revenue))
        if company.headquarters_city:
            props["city"] = company.headquarters_city
        if company.headquarters_state:
            props["state"] = company.headquarters_state
        if company.headquarters_country:
            props["country"] = company.headquarters_country
        if company.linkedin_url:
            props["linkedin_company_page"] = company.linkedin_url
        if company.founded_year:
            props["founded_year"] = str(company.founded_year)

        # Custom properties
        props["enrichment_source"] = ", ".join(company.enrichment_sources)

        if company.tech_stack:
            props["tech_stack"] = ", ".join(company.tech_stack[:50])  # Limit
        if company.funding and company.funding.last_round_type:
            props["funding_stage"] = company.funding.last_round_type
        if company.employee_range:
            props["employee_count_range"] = company.employee_range

        return props

    def _find_contact_by_email(self, email: str) -> Optional[str]:
        """Find a contact by email, return HubSpot ID if found."""
        try:
            from hubspot.crm.contacts import (
                PublicObjectSearchRequest,
                Filter,
                FilterGroup,
            )

            filter_ = Filter(property_name="email", operator="EQ", value=email)
            filter_group = FilterGroup(filters=[filter_])
            search_request = PublicObjectSearchRequest(
                filter_groups=[filter_group],
                limit=1,
            )

            result = self.client.crm.contacts.search_api.do_search(
                public_object_search_request=search_request
            )

            if result.results:
                return result.results[0].id
            return None
        except Exception:
            return None

    def _find_company_by_domain(self, domain: str) -> Optional[str]:
        """Find a company by domain, return HubSpot ID if found."""
        try:
            from hubspot.crm.companies import (
                PublicObjectSearchRequest,
                Filter,
                FilterGroup,
            )

            filter_ = Filter(property_name="domain", operator="EQ", value=domain)
            filter_group = FilterGroup(filters=[filter_])
            search_request = PublicObjectSearchRequest(
                filter_groups=[filter_group],
                limit=1,
            )

            result = self.client.crm.companies.search_api.do_search(
                public_object_search_request=search_request
            )

            if result.results:
                return result.results[0].id
            return None
        except Exception:
            return None

    def _associate_contact_to_company(
        self,
        contact_id: str,
        company_id: str,
    ) -> bool:
        """Associate a contact with a company in HubSpot."""
        try:
            self.client.crm.contacts.associations_api.create(
                contact_id=contact_id,
                to_object_type="companies",
                to_object_id=company_id,
                association_type="contact_to_company",
            )
            return True
        except Exception:
            return False

    def sync_batch(
        self,
        leads: list[tuple[Contact, Optional[Company]]],
    ) -> dict:
        """
        Sync multiple leads to HubSpot.

        Args:
            leads: List of (contact, company) tuples

        Returns:
            Summary dict with success/failure counts
        """
        results = {
            "contacts_synced": 0,
            "contacts_failed": 0,
            "companies_synced": 0,
            "companies_failed": 0,
            "associations_created": 0,
        }

        for contact, company in leads:
            company_id = None
            if company:
                company_id = self.sync_company(company)
                if company_id:
                    results["companies_synced"] += 1
                else:
                    results["companies_failed"] += 1

            contact_id = self.sync_contact(contact, company_id)
            if contact_id:
                results["contacts_synced"] += 1
                if company_id:
                    results["associations_created"] += 1
            else:
                results["contacts_failed"] += 1

        return results

    def enroll_in_sequence(
        self,
        contact_id: str,
        sequence_id: str,
        sender_email: str,
    ) -> bool:
        """
        Enroll a contact in a HubSpot sequence.

        Args:
            contact_id: HubSpot contact ID
            sequence_id: HubSpot sequence ID
            sender_email: Email of the sequence sender

        Returns:
            True if enrollment successful
        """
        try:
            # Note: Sequence enrollment requires Sales Hub
            # This is a simplified example - actual implementation may vary
            self.client.crm.objects.basic_api.create(
                object_type="sequence_enrollments",
                simple_public_object_input={
                    "properties": {
                        "hs_contact_id": contact_id,
                        "hs_sequence_id": sequence_id,
                        "hs_sender_email": sender_email,
                    }
                },
            )
            return True
        except Exception as e:
            print(f"Error enrolling contact {contact_id} in sequence: {e}")
            return False
