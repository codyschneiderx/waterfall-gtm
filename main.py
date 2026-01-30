#!/usr/bin/env python3
"""
Waterfall GTM - Lead Enrichment System

A cascading lead enrichment pipeline that:
1. Enriches companies via Apollo → Clearbit → ZoomInfo
2. Enriches contacts via Apollo → Hunter → Prospeo → Dropcontact
3. Verifies emails via ZeroBounce
4. Scores leads based on ICP fit + intent signals
5. Generates AI-powered personalized messaging
6. Syncs to HubSpot CRM
"""

import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import click
import pandas as pd
import yaml
from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table

from enrichers import (
    ApolloEnricher,
    ClearbitEnricher,
    DropcontactEnricher,
    HunterEnricher,
    ProspeoEnricher,
    ZeroBounceEnricher,
    ZoomInfoEnricher,
)
from integrations import HubSpotIntegration
from models import Company, Contact
from processors import AIResearcher, LeadScorer, MessagingGenerator, WaterfallProcessor
from utils import RateLimiter

# Load environment variables
load_dotenv()

console = Console()


def load_config(config_path: str = "config.yaml") -> dict:
    """Load configuration from YAML file with environment variable substitution."""
    with open(config_path) as f:
        config_str = f.read()

    # Substitute environment variables
    for key, value in os.environ.items():
        config_str = config_str.replace(f"${{{key}}}", value)

    return yaml.safe_load(config_str)


def get_api_key(config: dict, provider: str) -> str:
    """Get API key from config, falling back to environment variable."""
    key = config.get("api_keys", {}).get(provider, "")
    if not key or key.startswith("${"):
        # Try environment variable directly
        env_var = f"{provider.upper()}_API_KEY"
        key = os.environ.get(env_var, "")
    return key


def initialize_enrichers(config: dict) -> tuple[list, list]:
    """Initialize company and contact enrichers based on config."""
    company_enrichers = []
    contact_enrichers = []

    waterfall_config = config.get("waterfall", {})

    # Company enrichers
    for provider in waterfall_config.get("company", ["apollo", "clearbit", "zoominfo"]):
        api_key = get_api_key(config, provider)
        if not api_key:
            console.print(f"[yellow]Warning: No API key for {provider}, skipping[/yellow]")
            continue

        if provider == "apollo":
            company_enrichers.append(ApolloEnricher(api_key))
        elif provider == "clearbit":
            company_enrichers.append(ClearbitEnricher(api_key))
        elif provider == "zoominfo":
            company_enrichers.append(ZoomInfoEnricher(api_key))

    # Contact enrichers
    for provider in waterfall_config.get("contact", ["apollo", "hunter", "prospeo", "dropcontact"]):
        api_key = get_api_key(config, provider)
        if not api_key:
            console.print(f"[yellow]Warning: No API key for {provider}, skipping[/yellow]")
            continue

        if provider == "apollo":
            contact_enrichers.append(ApolloEnricher(api_key))
        elif provider == "hunter":
            contact_enrichers.append(HunterEnricher(api_key))
        elif provider == "prospeo":
            contact_enrichers.append(ProspeoEnricher(api_key))
        elif provider == "dropcontact":
            contact_enrichers.append(DropcontactEnricher(api_key))

    return company_enrichers, contact_enrichers


def parse_input_csv(file_path: str) -> pd.DataFrame:
    """Parse input CSV file with lead data."""
    df = pd.read_csv(file_path)

    # Normalize column names
    df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")

    # Required columns
    required = ["first_name", "last_name", "domain"]
    missing = [col for col in required if col not in df.columns]

    if missing:
        # Try alternative column names
        alternatives = {
            "first_name": ["firstname", "first"],
            "last_name": ["lastname", "last", "surname"],
            "domain": ["company_domain", "website", "company_website"],
        }
        for col in missing:
            for alt in alternatives.get(col, []):
                if alt in df.columns:
                    df[col] = df[alt]
                    break

    # Final check
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    return df


def export_results(
    contacts: list[Contact],
    companies: dict[str, Company],
    output_path: str,
) -> None:
    """Export enriched results to CSV."""
    rows = []

    for contact in contacts:
        company = companies.get(contact.company_domain)

        row = {
            # Contact fields
            "first_name": contact.first_name,
            "last_name": contact.last_name,
            "email": contact.email,
            "email_verified": contact.email_verification_status.value,
            "phone": contact.phone,
            "mobile": contact.mobile,
            "title": contact.title,
            "seniority": contact.seniority,
            "department": contact.department,
            "linkedin_url": contact.linkedin_url,
            "city": contact.city,
            "state": contact.state,
            "country": contact.country,
            # Scoring
            "icp_score": contact.icp_score,
            "intent_score": contact.intent_score,
            "total_score": contact.total_score,
            "segment": contact.segment.value,
            # AI content
            "ai_summary": contact.ai_summary,
            "ai_icebreaker": contact.ai_icebreaker,
            "ai_linkedin_message": contact.ai_linkedin_message,
            "trigger_events": "; ".join(contact.trigger_events),
            # Metadata
            "enrichment_sources": ", ".join(contact.enrichment_sources),
            "hubspot_contact_id": contact.hubspot_contact_id,
        }

        # Company fields
        if company:
            row.update({
                "company_name": company.name,
                "company_domain": company.domain,
                "company_industry": company.industry,
                "company_employees": company.employee_count,
                "company_revenue": company.revenue,
                "company_tech_stack": ", ".join(company.tech_stack[:10]) if company.tech_stack else "",
                "company_linkedin": company.linkedin_url,
                "company_funding_total": company.funding.total_raised if company.funding else None,
                "company_funding_stage": company.funding.last_round_type if company.funding else None,
            })
        else:
            row.update({
                "company_name": contact.company_name,
                "company_domain": contact.company_domain,
            })

        # Email variants (up to 3)
        for i, variant in enumerate(contact.ai_email_variants[:3], 1):
            row[f"email_variant_{i}"] = variant

        rows.append(row)

    df = pd.DataFrame(rows)
    df.to_csv(output_path, index=False)
    console.print(f"[green]Results exported to {output_path}[/green]")


def print_summary(
    contacts: list[Contact],
    companies: dict[str, Company],
) -> None:
    """Print summary statistics."""
    table = Table(title="Enrichment Summary")

    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")

    # Contact stats
    total = len(contacts)
    with_email = sum(1 for c in contacts if c.email)
    verified = sum(1 for c in contacts if c.email_verification_status.value == "valid")
    with_phone = sum(1 for c in contacts if c.phone or c.mobile)
    with_linkedin = sum(1 for c in contacts if c.linkedin_url)

    table.add_row("Total Contacts", str(total))
    table.add_row("With Email", f"{with_email} ({100*with_email/total:.1f}%)")
    table.add_row("Verified Emails", f"{verified} ({100*verified/total:.1f}%)")
    table.add_row("With Phone", f"{with_phone} ({100*with_phone/total:.1f}%)")
    table.add_row("With LinkedIn", f"{with_linkedin} ({100*with_linkedin/total:.1f}%)")

    # Company stats
    table.add_row("Companies Enriched", str(len(companies)))

    # Scoring stats
    high_touch = sum(1 for c in contacts if c.segment.value == "high_touch")
    standard = sum(1 for c in contacts if c.segment.value == "standard")
    nurture = sum(1 for c in contacts if c.segment.value == "nurture")
    avg_score = sum(c.total_score for c in contacts) / total if total > 0 else 0

    table.add_row("", "")
    table.add_row("Average Score", f"{avg_score:.1f}")
    table.add_row("High Touch (80+)", f"{high_touch} ({100*high_touch/total:.1f}%)")
    table.add_row("Standard (50-79)", f"{standard} ({100*standard/total:.1f}%)")
    table.add_row("Nurture (<50)", f"{nurture} ({100*nurture/total:.1f}%)")

    console.print(table)


@click.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option(
    "--output", "-o",
    default=None,
    help="Output CSV file path (default: enriched_<timestamp>.csv)",
)
@click.option(
    "--config", "-c",
    default="config.yaml",
    help="Path to config file",
)
@click.option(
    "--skip-company",
    is_flag=True,
    help="Skip company enrichment",
)
@click.option(
    "--skip-ai",
    is_flag=True,
    help="Skip AI research and messaging",
)
@click.option(
    "--skip-verify",
    is_flag=True,
    help="Skip email verification",
)
@click.option(
    "--skip-hubspot",
    is_flag=True,
    help="Skip HubSpot sync",
)
@click.option(
    "--limit", "-n",
    default=None,
    type=int,
    help="Limit number of leads to process",
)
@click.option(
    "--value-prop",
    default="",
    help="Your value proposition for messaging generation",
)
@click.option(
    "--sender-name",
    default="",
    help="Sender name for messaging",
)
@click.option(
    "--sender-company",
    default="",
    help="Sender company for messaging",
)
def main(
    input_file: str,
    output: Optional[str],
    config: str,
    skip_company: bool,
    skip_ai: bool,
    skip_verify: bool,
    skip_hubspot: bool,
    limit: Optional[int],
    value_prop: str,
    sender_name: str,
    sender_company: str,
) -> None:
    """
    Enrich leads from INPUT_FILE through the waterfall pipeline.

    Example:
        python main.py leads.csv -o enriched.csv --value-prop "We help teams automate outreach"
    """
    console.print("[bold blue]Waterfall GTM - Lead Enrichment System[/bold blue]\n")

    # Load config
    try:
        cfg = load_config(config)
    except FileNotFoundError:
        console.print(f"[red]Config file not found: {config}[/red]")
        sys.exit(1)

    # Parse input
    console.print(f"Loading leads from {input_file}...")
    try:
        df = parse_input_csv(input_file)
    except Exception as e:
        console.print(f"[red]Error parsing input file: {e}[/red]")
        sys.exit(1)

    if limit:
        df = df.head(limit)

    console.print(f"Found {len(df)} leads to process\n")

    # Initialize components
    company_enrichers, contact_enrichers = initialize_enrichers(cfg)

    if not contact_enrichers:
        console.print("[red]No contact enrichers configured with valid API keys[/red]")
        sys.exit(1)

    waterfall = WaterfallProcessor(
        company_enrichers=company_enrichers,
        contact_enrichers=contact_enrichers,
        merge_results=True,
    )

    rate_limiter = RateLimiter(cfg.get("rate_limits", {}))
    scorer = LeadScorer(cfg.get("scoring", {}))

    # Optional components
    zerobounce = None
    if not skip_verify:
        zb_key = get_api_key(cfg, "zerobounce")
        if zb_key:
            zerobounce = ZeroBounceEnricher(zb_key)

    ai_researcher = None
    messaging_gen = None
    if not skip_ai:
        openai_key = get_api_key(cfg, "openai")
        if openai_key:
            ai_config = cfg.get("ai", {})
            ai_researcher = AIResearcher(
                api_key=openai_key,
                model=ai_config.get("model", "gpt-4-turbo-preview"),
                max_tokens=ai_config.get("max_tokens", 1000),
                temperature=ai_config.get("temperature", 0.7),
            )
            messaging_gen = MessagingGenerator(
                api_key=openai_key,
                model=ai_config.get("model", "gpt-4-turbo-preview"),
            )

    hubspot = None
    if not skip_hubspot:
        hs_key = get_api_key(cfg, "hubspot")
        if hs_key:
            hubspot = HubSpotIntegration(hs_key, cfg.get("hubspot", {}))

    # Process leads
    enriched_contacts: list[Contact] = []
    enriched_companies: dict[str, Company] = {}

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Enriching leads...", total=len(df))

        for idx, row in df.iterrows():
            first_name = str(row.get("first_name", "")).strip()
            last_name = str(row.get("last_name", "")).strip()
            domain = str(row.get("domain", "")).strip()
            company_name = str(row.get("company_name", row.get("company", ""))).strip() or None

            if not domain:
                progress.advance(task)
                continue

            # Rate limit
            for enricher in company_enrichers + contact_enrichers:
                rate_limiter.wait_if_needed(enricher.name)

            # Company enrichment
            company = None
            if not skip_company and domain not in enriched_companies:
                company, _ = waterfall.enrich_company(domain)
                if company:
                    enriched_companies[domain] = company
            elif domain in enriched_companies:
                company = enriched_companies[domain]

            # Contact enrichment
            contact, _ = waterfall.enrich_contact(
                first_name=first_name,
                last_name=last_name,
                domain=domain,
                company_name=company_name,
            )

            if not contact:
                # Create basic contact if enrichment failed
                contact = Contact(
                    first_name=first_name,
                    last_name=last_name,
                    full_name=f"{first_name} {last_name}",
                    company_domain=domain,
                    company_name=company_name,
                )

            # Email verification
            if zerobounce and contact.email:
                rate_limiter.wait_if_needed("zerobounce")
                contact = zerobounce.verify_and_update_contact(contact)

            # Scoring
            contact = scorer.score_lead(contact, company)

            # AI research and messaging
            if ai_researcher:
                rate_limiter.wait_if_needed("openai")
                contact = ai_researcher.research_contact(contact, company)

            if messaging_gen:
                rate_limiter.wait_if_needed("openai")
                contact = messaging_gen.generate_messaging(
                    contact=contact,
                    company=company,
                    value_prop=value_prop,
                    sender_name=sender_name,
                    sender_company=sender_company,
                )

            # HubSpot sync
            if hubspot:
                rate_limiter.wait_if_needed("hubspot")
                contact_id, company_id = hubspot.sync_lead(contact, company)
                if contact_id:
                    contact.hubspot_contact_id = contact_id
                if company_id and company:
                    contact.hubspot_company_id = company_id

            enriched_contacts.append(contact)
            progress.advance(task)

    # Export results
    if not output:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output = f"enriched_{timestamp}.csv"

    export_results(enriched_contacts, enriched_companies, output)

    # Print summary
    console.print()
    print_summary(enriched_contacts, enriched_companies)

    # Cleanup
    for enricher in company_enrichers + contact_enrichers:
        enricher.close()


if __name__ == "__main__":
    main()
