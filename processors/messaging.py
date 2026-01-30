from typing import Optional

from openai import OpenAI

from models.company import Company
from models.contact import Contact, Segment


class MessagingGenerator:
    """
    Generate personalized outreach messaging using AI.
    Creates email variants and LinkedIn messages based on segment.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4-turbo-preview",
        max_tokens: int = 1000,
        temperature: float = 0.7,
    ):
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature

        # Default templates for different segments
        self.email_templates = {
            Segment.HIGH_TOUCH: None,  # Fully custom
            Segment.STANDARD: self._get_standard_template(),
            Segment.NURTURE: self._get_nurture_template(),
        }

    def generate_messaging(
        self,
        contact: Contact,
        company: Optional[Company] = None,
        value_prop: str = "",
        sender_name: str = "",
        sender_company: str = "",
    ) -> Contact:
        """
        Generate all messaging variants for a contact.

        Args:
            contact: Contact with AI research already completed
            company: Optional company data
            value_prop: Your value proposition
            sender_name: Name of the sender
            sender_company: Sender's company name

        Returns:
            Contact with messaging added
        """
        context = {
            "contact": contact,
            "company": company,
            "value_prop": value_prop,
            "sender_name": sender_name,
            "sender_company": sender_company,
        }

        # Generate email variants based on segment
        contact.ai_email_variants = self._generate_email_variants(context)

        # Generate LinkedIn connection message
        contact.ai_linkedin_message = self._generate_linkedin_message(context)

        return contact

    def _generate_email_variants(self, context: dict) -> list[str]:
        """Generate 2-3 email variants based on segment."""
        contact = context["contact"]
        segment = contact.segment

        if segment == Segment.HIGH_TOUCH:
            # Fully custom emails for high-value leads
            return self._generate_custom_emails(context)
        elif segment == Segment.STANDARD:
            # Semi-personalized with template structure
            return self._generate_standard_emails(context)
        else:
            # Template-based with light personalization
            return self._generate_nurture_emails(context)

    def _generate_custom_emails(self, context: dict) -> list[str]:
        """Generate fully custom emails for high-touch leads."""
        contact = context["contact"]
        company = context["company"]

        prompt = self._build_email_prompt(
            contact=contact,
            company=company,
            value_prop=context.get("value_prop", ""),
            sender_name=context.get("sender_name", ""),
            sender_company=context.get("sender_company", ""),
            style="highly personalized and researched",
            num_variants=3,
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": """You are an expert B2B sales copywriter. Write emails that:
- Are highly personalized with specific details about the recipient
- Reference their recent activity, company news, or trigger events
- Are conversational and human, not corporate
- Keep subject lines under 50 characters
- Keep body under 150 words
- Have a clear but soft call-to-action
- NEVER use generic phrases like "I hope this email finds you well"

Format each email as:
SUBJECT: [subject line]
---
[email body]

===
(between variants)""",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature,
            )
            content = response.choices[0].message.content.strip()
            return self._parse_email_variants(content)
        except Exception as e:
            return [f"Error generating email: {str(e)}"]

    def _generate_standard_emails(self, context: dict) -> list[str]:
        """Generate semi-personalized emails for standard leads."""
        contact = context["contact"]
        company = context["company"]

        prompt = self._build_email_prompt(
            contact=contact,
            company=company,
            value_prop=context.get("value_prop", ""),
            sender_name=context.get("sender_name", ""),
            sender_company=context.get("sender_company", ""),
            style="professional with personalized opening",
            num_variants=2,
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": """You are a B2B sales copywriter. Write emails that:
- Have a personalized opening line based on their role or company
- Follow a proven cold email structure
- Keep subject lines under 50 characters
- Keep body under 120 words
- Include a question or soft CTA at the end
- Sound human and conversational

Format each email as:
SUBJECT: [subject line]
---
[email body]

===
(between variants)""",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=800,
                temperature=self.temperature,
            )
            content = response.choices[0].message.content.strip()
            return self._parse_email_variants(content)
        except Exception as e:
            return [f"Error generating email: {str(e)}"]

    def _generate_nurture_emails(self, context: dict) -> list[str]:
        """Generate template-based emails for nurture leads."""
        contact = context["contact"]
        company = context["company"]
        template = self.email_templates[Segment.NURTURE]

        # Light personalization
        first_name = contact.first_name or "there"
        company_name = (company.name if company else contact.company_name) or "your company"
        title = contact.title or "your role"
        sender_name = context.get("sender_name", "[Your Name]")
        sender_company = context.get("sender_company", "[Company]")

        # Fill in template
        email = template.format(
            first_name=first_name,
            company_name=company_name,
            title=title,
            sender_name=sender_name,
            sender_company=sender_company,
            value_prop=context.get("value_prop", "help companies like yours"),
        )

        return [email]

    def _generate_linkedin_message(self, context: dict) -> str:
        """Generate a LinkedIn connection request message."""
        contact = context["contact"]
        company = context["company"]

        # LinkedIn messages must be under 300 characters
        prompt = f"""Write a LinkedIn connection request message (max 280 characters) for:

Name: {contact.full_name or f"{contact.first_name} {contact.last_name}"}
Title: {contact.title or "Professional"}
Company: {company.name if company else contact.company_name or "their company"}

{f"Icebreaker context: {contact.ai_icebreaker}" if contact.ai_icebreaker else ""}

The message should:
- Be personal and specific
- NOT mention selling anything
- Express genuine interest in connecting
- Be under 280 characters total"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You write brief, genuine LinkedIn connection requests. Never sound salesy. Keep under 280 characters.",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=100,
                temperature=self.temperature,
            )
            message = response.choices[0].message.content.strip()
            # Ensure under 300 chars
            if len(message) > 300:
                message = message[:297] + "..."
            return message
        except Exception as e:
            return f"Error generating message: {str(e)}"

    def _build_email_prompt(
        self,
        contact: Contact,
        company: Optional[Company],
        value_prop: str,
        sender_name: str,
        sender_company: str,
        style: str,
        num_variants: int,
    ) -> str:
        """Build the prompt for email generation."""
        lines = [f"Write {num_variants} {style} cold email variants for:"]
        lines.append("")

        # Contact info
        if contact.full_name:
            lines.append(f"Name: {contact.full_name}")
        elif contact.first_name:
            lines.append(f"First name: {contact.first_name}")

        if contact.title:
            lines.append(f"Title: {contact.title}")

        if contact.department:
            lines.append(f"Department: {contact.department}")

        # Company info
        if company:
            lines.append(f"Company: {company.name}")
            if company.industry:
                lines.append(f"Industry: {company.industry}")
            if company.employee_count:
                lines.append(f"Size: ~{company.employee_count} employees")
        elif contact.company_name:
            lines.append(f"Company: {contact.company_name}")

        # Personalization context
        if contact.ai_icebreaker:
            lines.append(f"\nPersonalization hook: {contact.ai_icebreaker}")

        if contact.trigger_events:
            lines.append(f"\nTrigger events:")
            for event in contact.trigger_events[:3]:
                lines.append(f"- {event}")

        if contact.ai_summary:
            lines.append(f"\nAbout them: {contact.ai_summary}")

        # Sender info
        lines.append(f"\nSending from: {sender_name} at {sender_company}")
        if value_prop:
            lines.append(f"Value proposition: {value_prop}")

        return "\n".join(lines)

    def _parse_email_variants(self, content: str) -> list[str]:
        """Parse generated content into separate email variants."""
        # Split by the === separator
        variants = content.split("===")
        emails = []

        for variant in variants:
            variant = variant.strip()
            if variant and "SUBJECT:" in variant:
                emails.append(variant)

        return emails if emails else [content]

    @staticmethod
    def _get_standard_template() -> str:
        """Standard email template with personalization placeholders."""
        return """SUBJECT: Quick question about {company_name}
---
Hi {first_name},

{{personalized_opener}}

I work with {title}s at companies like {company_name} to {value_prop}.

Would you be open to a quick chat this week?

Best,
{sender_name}
{sender_company}"""

    @staticmethod
    def _get_nurture_template() -> str:
        """Nurture email template for lower-priority leads."""
        return """SUBJECT: Resource for {title}s
---
Hi {first_name},

I came across {company_name} and thought you might find this relevant.

We help companies {value_prop}, and I wanted to share a quick resource that's helped other teams.

No pressure at all - just thought it might be useful.

Best,
{sender_name}
{sender_company}"""

    def generate_batch(
        self,
        leads: list[tuple[Contact, Optional[Company]]],
        value_prop: str = "",
        sender_name: str = "",
        sender_company: str = "",
    ) -> list[Contact]:
        """
        Generate messaging for multiple contacts.

        Args:
            leads: List of (contact, company) tuples
            value_prop: Your value proposition
            sender_name: Name of the sender
            sender_company: Sender's company name

        Returns:
            List of contacts with messaging added
        """
        results = []
        for contact, company in leads:
            contact_with_messaging = self.generate_messaging(
                contact=contact,
                company=company,
                value_prop=value_prop,
                sender_name=sender_name,
                sender_company=sender_company,
            )
            results.append(contact_with_messaging)
        return results
