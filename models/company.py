from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class FundingInfo(BaseModel):
    """Funding round information."""

    total_raised: Optional[float] = None
    last_round_type: Optional[str] = None
    last_round_amount: Optional[float] = None
    last_round_date: Optional[datetime] = None
    investors: list[str] = Field(default_factory=list)


class HiringSignals(BaseModel):
    """Hiring activity signals."""

    open_positions: int = 0
    departments_hiring: list[str] = Field(default_factory=list)
    growth_rate: Optional[float] = None  # Percentage growth in headcount


class Company(BaseModel):
    """Company data model with all enrichable fields."""

    # Core identifiers
    domain: str
    name: Optional[str] = None

    # Firmographics
    industry: Optional[str] = None
    sub_industry: Optional[str] = None
    employee_count: Optional[int] = None
    employee_range: Optional[str] = None
    revenue: Optional[float] = None
    revenue_range: Optional[str] = None
    founded_year: Optional[int] = None

    # Location
    headquarters_city: Optional[str] = None
    headquarters_state: Optional[str] = None
    headquarters_country: Optional[str] = None
    address: Optional[str] = None

    # Technographics
    tech_stack: list[str] = Field(default_factory=list)

    # Social & web presence
    linkedin_url: Optional[str] = None
    twitter_url: Optional[str] = None
    facebook_url: Optional[str] = None
    crunchbase_url: Optional[str] = None

    # Signals
    funding: Optional[FundingInfo] = None
    hiring: Optional[HiringSignals] = None

    # Description
    description: Optional[str] = None
    short_description: Optional[str] = None

    # Classification
    is_b2b: Optional[bool] = None
    is_public: Optional[bool] = None
    stock_symbol: Optional[str] = None

    # Metadata
    enriched_at: Optional[datetime] = None
    enrichment_sources: list[str] = Field(default_factory=list)


class CompanyEnrichmentResult(BaseModel):
    """Result from a company enrichment attempt."""

    success: bool
    company: Optional[Company] = None
    source: str
    error: Optional[str] = None
    fields_enriched: list[str] = Field(default_factory=list)
    raw_response: Optional[dict] = None
