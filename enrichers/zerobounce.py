from typing import Optional

from models.company import Company, CompanyEnrichmentResult
from models.contact import Contact, ContactEnrichmentResult, EmailVerificationStatus

from .base import BaseEnricher


class ZeroBounceEnricher(BaseEnricher):
    """
    ZeroBounce email verification provider.
    Primary purpose is email validation, not enrichment.
    """

    name = "zerobounce"
    base_url = "https://api.zerobounce.net/v2"

    def _get_headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def enrich_company(self, domain: str) -> CompanyEnrichmentResult:
        """
        ZeroBounce doesn't provide company enrichment.
        Returns not implemented.
        """
        return CompanyEnrichmentResult(
            success=False,
            source=self.name,
            error="ZeroBounce does not support company enrichment",
        )

    def enrich_contact(
        self,
        first_name: str,
        last_name: str,
        domain: str,
        company_name: Optional[str] = None,
    ) -> ContactEnrichmentResult:
        """
        ZeroBounce doesn't find contacts.
        Use verify_email instead for email validation.
        """
        return ContactEnrichmentResult(
            success=False,
            source=self.name,
            error="ZeroBounce does not support contact finding. Use verify_email instead.",
        )

    def verify_email(self, email: str, ip_address: Optional[str] = None) -> dict:
        """
        Verify an email address using ZeroBounce.

        Args:
            email: Email address to verify
            ip_address: Optional IP address for additional context

        Returns:
            Dict with verification results including status, sub_status, and more
        """
        try:
            params = {
                "api_key": self.api_key,
                "email": email,
            }
            if ip_address:
                params["ip_address"] = ip_address

            response = self._make_request(
                method="GET",
                endpoint="/validate",
                params=params,
            )

            return {
                "email": email,
                "status": response.get("status"),
                "sub_status": response.get("sub_status"),
                "account": response.get("account"),
                "domain": response.get("domain"),
                "did_you_mean": response.get("did_you_mean"),
                "domain_age_days": response.get("domain_age_days"),
                "free_email": response.get("free_email"),
                "mx_found": response.get("mx_found"),
                "mx_record": response.get("mx_record"),
                "smtp_provider": response.get("smtp_provider"),
                "first_name": response.get("firstname"),
                "last_name": response.get("lastname"),
                "gender": response.get("gender"),
                "city": response.get("city"),
                "region": response.get("region"),
                "country": response.get("country"),
                "processed_at": response.get("processed_at"),
            }

        except Exception as e:
            return {
                "email": email,
                "status": "error",
                "error": str(e),
            }

    def verify_batch(self, emails: list[str]) -> list[dict]:
        """
        Verify multiple emails in batch.

        Args:
            emails: List of email addresses to verify

        Returns:
            List of verification results
        """
        try:
            # ZeroBounce batch requires file upload, using individual calls here
            # For large batches, consider using their batch file API
            results = []
            for email in emails:
                result = self.verify_email(email)
                results.append(result)
            return results

        except Exception as e:
            return [{"email": email, "status": "error", "error": str(e)} for email in emails]

    def get_credits(self) -> dict:
        """Get remaining API credits."""
        try:
            response = self._make_request(
                method="GET",
                endpoint="/getcredits",
                params={"api_key": self.api_key},
            )
            return {
                "credits": response.get("Credits", 0),
            }
        except Exception as e:
            return {"credits": -1, "error": str(e)}

    @staticmethod
    def map_status_to_enum(status: str, sub_status: Optional[str] = None) -> EmailVerificationStatus:
        """
        Map ZeroBounce status to EmailVerificationStatus enum.

        Args:
            status: ZeroBounce status string
            sub_status: Optional sub-status for more detail

        Returns:
            EmailVerificationStatus enum value
        """
        status_lower = status.lower() if status else ""

        if status_lower == "valid":
            return EmailVerificationStatus.VALID
        elif status_lower == "invalid":
            return EmailVerificationStatus.INVALID
        elif status_lower == "catch-all":
            return EmailVerificationStatus.CATCH_ALL
        elif status_lower == "unknown":
            return EmailVerificationStatus.UNKNOWN
        elif status_lower == "spamtrap":
            return EmailVerificationStatus.SPAMTRAP
        elif status_lower == "abuse":
            return EmailVerificationStatus.ABUSE
        elif status_lower == "do_not_mail":
            return EmailVerificationStatus.DO_NOT_MAIL
        else:
            return EmailVerificationStatus.UNKNOWN

    def verify_and_update_contact(self, contact: Contact) -> Contact:
        """
        Verify contact's email and update the verification status.

        Args:
            contact: Contact with email to verify

        Returns:
            Updated Contact with verification status
        """
        if not contact.email:
            contact.email_verification_status = EmailVerificationStatus.UNVERIFIED
            return contact

        result = self.verify_email(contact.email)
        contact.email_verification_status = self.map_status_to_enum(
            result.get("status", "unknown"),
            result.get("sub_status"),
        )

        # Update contact with additional info from ZeroBounce if available
        if result.get("first_name") and not contact.first_name:
            contact.first_name = result["first_name"]
        if result.get("last_name") and not contact.last_name:
            contact.last_name = result["last_name"]
        if result.get("city") and not contact.city:
            contact.city = result["city"]
        if result.get("country") and not contact.country:
            contact.country = result["country"]

        return contact
