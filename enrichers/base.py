from abc import ABC, abstractmethod
from typing import Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from models.company import Company, CompanyEnrichmentResult
from models.contact import Contact, ContactEnrichmentResult


class BaseEnricher(ABC):
    """Abstract base class for all enrichment providers."""

    name: str = "base"
    base_url: str = ""

    def __init__(self, api_key: str, timeout: float = 30.0):
        self.api_key = api_key
        self.timeout = timeout
        self._client: Optional[httpx.Client] = None

    @property
    def client(self) -> httpx.Client:
        """Lazy initialization of HTTP client."""
        if self._client is None:
            self._client = httpx.Client(
                timeout=self.timeout,
                headers=self._get_headers(),
            )
        return self._client

    def _get_headers(self) -> dict[str, str]:
        """Get default headers for API requests. Override in subclasses."""
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[dict] = None,
        json_data: Optional[dict] = None,
    ) -> dict:
        """Make an HTTP request with retry logic."""
        url = f"{self.base_url}{endpoint}"
        response = self.client.request(
            method=method,
            url=url,
            params=params,
            json=json_data,
        )
        response.raise_for_status()
        return response.json()

    @abstractmethod
    def enrich_company(self, domain: str) -> CompanyEnrichmentResult:
        """
        Enrich company data by domain.

        Args:
            domain: Company domain (e.g., "acme.com")

        Returns:
            CompanyEnrichmentResult with enriched company data or error
        """
        pass

    @abstractmethod
    def enrich_contact(
        self,
        first_name: str,
        last_name: str,
        domain: str,
        company_name: Optional[str] = None,
    ) -> ContactEnrichmentResult:
        """
        Enrich contact data by name and company domain.

        Args:
            first_name: Contact's first name
            last_name: Contact's last name
            domain: Company domain
            company_name: Optional company name for better matching

        Returns:
            ContactEnrichmentResult with enriched contact data or error
        """
        pass

    def _create_company_from_response(self, data: dict) -> Company:
        """
        Create a Company model from API response.
        Override in subclasses to handle provider-specific response formats.
        """
        return Company(domain=data.get("domain", ""))

    def _create_contact_from_response(self, data: dict) -> Contact:
        """
        Create a Contact model from API response.
        Override in subclasses to handle provider-specific response formats.
        """
        return Contact()

    def close(self) -> None:
        """Close the HTTP client."""
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
