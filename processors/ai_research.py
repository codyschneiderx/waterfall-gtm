import json
from typing import Optional

from openai import OpenAI

from models.company import Company
from models.contact import Contact


class AIResearcher:
    """
    AI-powered research layer using GPT-4 for:
    - LinkedIn post analysis
    - Role/KPI summarization
    - Trigger event detection
    - Personalized icebreaker generation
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

    def research_contact(
        self,
        contact: Contact,
        company: Optional[Company] = None,
        linkedin_posts: Optional[list[str]] = None,
        news_articles: Optional[list[str]] = None,
    ) -> Contact:
        """
        Perform AI research on a contact and update with insights.

        Args:
            contact: Contact to research
            company: Optional company data for context
            linkedin_posts: Optional list of recent LinkedIn posts
            news_articles: Optional list of relevant news snippets

        Returns:
            Contact with AI-generated insights
        """
        # Store LinkedIn posts for reference
        if linkedin_posts:
            contact.recent_linkedin_posts = linkedin_posts[:5]

        # Generate AI summary
        contact.ai_summary = self._generate_summary(contact, company, linkedin_posts)

        # Detect trigger events
        trigger_events = self._detect_triggers(contact, company, news_articles)
        contact.trigger_events = trigger_events

        # Generate personalized icebreaker
        contact.ai_icebreaker = self._generate_icebreaker(
            contact, company, linkedin_posts, trigger_events
        )

        return contact

    def _generate_summary(
        self,
        contact: Contact,
        company: Optional[Company],
        linkedin_posts: Optional[list[str]],
    ) -> str:
        """Generate a brief summary of the contact's role and potential KPIs."""
        context = self._build_contact_context(contact, company)

        posts_context = ""
        if linkedin_posts:
            posts_context = f"\n\nRecent LinkedIn activity:\n" + "\n---\n".join(
                linkedin_posts[:3]
            )

        prompt = f"""Based on the following information about a business contact, provide a brief 2-3 sentence summary of their role, likely responsibilities, and potential KPIs they care about.

Contact Information:
{context}
{posts_context}

Provide a concise professional summary focusing on what this person likely cares about in their role."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a B2B sales researcher. Provide concise, actionable insights about business contacts.",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=200,
                temperature=self.temperature,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            return f"Unable to generate summary: {str(e)}"

    def _detect_triggers(
        self,
        contact: Contact,
        company: Optional[Company],
        news_articles: Optional[list[str]],
    ) -> list[str]:
        """Detect relevant trigger events from company and news data."""
        triggers = []

        # Check company signals
        if company:
            if company.funding and company.funding.last_round_amount:
                amount = company.funding.last_round_amount
                round_type = company.funding.last_round_type or "funding"
                triggers.append(f"Recent {round_type}: ${amount:,.0f}")

            if company.hiring and company.hiring.open_positions:
                count = company.hiring.open_positions
                triggers.append(f"Actively hiring: {count} open positions")

                if company.hiring.departments_hiring:
                    depts = ", ".join(company.hiring.departments_hiring[:3])
                    triggers.append(f"Hiring in: {depts}")

        # Analyze news for additional triggers
        if news_articles:
            news_triggers = self._analyze_news_triggers(news_articles, company)
            triggers.extend(news_triggers)

        return triggers[:5]  # Limit to top 5 triggers

    def _analyze_news_triggers(
        self,
        news_articles: list[str],
        company: Optional[Company],
    ) -> list[str]:
        """Use AI to extract trigger events from news articles."""
        if not news_articles:
            return []

        company_name = company.name if company else "the company"
        news_text = "\n---\n".join(news_articles[:5])

        prompt = f"""Analyze these news snippets about {company_name} and extract 1-3 relevant business trigger events that could be conversation starters for a B2B sales outreach.

Focus on:
- Product launches or announcements
- Executive changes
- Expansion news
- Partnership announcements
- Industry awards or recognition
- Market challenges they might be facing

News snippets:
{news_text}

Return a JSON array of 1-3 brief trigger event descriptions (each under 50 characters).
Example: ["Launched new AI product line", "Expanded to European market"]

If no relevant triggers found, return an empty array: []"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a B2B sales researcher. Extract actionable trigger events from news. Always respond with valid JSON array.",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=150,
                temperature=0.3,
            )
            content = response.choices[0].message.content.strip()
            # Parse JSON response
            triggers = json.loads(content)
            return triggers if isinstance(triggers, list) else []
        except Exception:
            return []

    def _generate_icebreaker(
        self,
        contact: Contact,
        company: Optional[Company],
        linkedin_posts: Optional[list[str]],
        trigger_events: list[str],
    ) -> str:
        """Generate a personalized icebreaker for outreach."""
        context = self._build_contact_context(contact, company)

        posts_context = ""
        if linkedin_posts:
            posts_context = f"\n\nRecent LinkedIn posts:\n" + "\n---\n".join(
                linkedin_posts[:2]
            )

        triggers_context = ""
        if trigger_events:
            triggers_context = f"\n\nTrigger events:\n- " + "\n- ".join(trigger_events)

        prompt = f"""Create a personalized icebreaker sentence for reaching out to this business contact. The icebreaker should:
1. Be specific to something about them or their company
2. Show you've done research
3. Be conversational, not salesy
4. Be 1-2 sentences max

Contact Information:
{context}
{posts_context}
{triggers_context}

Write a natural, personalized icebreaker that references something specific. Do NOT include any greeting or the person's name - just the icebreaker content itself."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a B2B sales professional writing personalized outreach. Be genuine and conversational, never generic or pushy.",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=100,
                temperature=self.temperature,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            return f"Unable to generate icebreaker: {str(e)}"

    def _build_contact_context(
        self,
        contact: Contact,
        company: Optional[Company],
    ) -> str:
        """Build context string for AI prompts."""
        lines = []

        if contact.full_name:
            lines.append(f"Name: {contact.full_name}")
        elif contact.first_name and contact.last_name:
            lines.append(f"Name: {contact.first_name} {contact.last_name}")

        if contact.title:
            lines.append(f"Title: {contact.title}")

        if contact.department:
            lines.append(f"Department: {contact.department}")

        if contact.seniority:
            lines.append(f"Seniority: {contact.seniority}")

        if company:
            if company.name:
                lines.append(f"Company: {company.name}")
            if company.industry:
                lines.append(f"Industry: {company.industry}")
            if company.employee_count:
                lines.append(f"Company size: ~{company.employee_count} employees")
            if company.description:
                lines.append(f"Company description: {company.short_description or company.description[:200]}")

        if contact.city or contact.country:
            location = ", ".join(filter(None, [contact.city, contact.state, contact.country]))
            lines.append(f"Location: {location}")

        return "\n".join(lines)

    def analyze_linkedin_posts(
        self,
        posts: list[str],
        contact: Contact,
    ) -> dict:
        """
        Analyze LinkedIn posts to extract insights about the contact.

        Returns dict with themes, tone, interests, and engagement topics.
        """
        if not posts:
            return {"themes": [], "tone": "", "interests": [], "topics": []}

        contact_name = contact.full_name or f"{contact.first_name} {contact.last_name}"
        posts_text = "\n---\n".join(posts[:5])

        prompt = f"""Analyze these LinkedIn posts from {contact_name} and extract insights about them.

Posts:
{posts_text}

Return a JSON object with:
- themes: array of 2-3 recurring themes in their content
- tone: brief description of their communication style
- interests: array of 2-3 professional interests
- topics: array of 2-3 topics they'd likely engage with

Example:
{{"themes": ["AI adoption", "team leadership"], "tone": "thought leader, educational", "interests": ["automation", "data-driven decisions"], "topics": ["industry trends", "best practices"]}}"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a social media analyst. Extract professional insights from LinkedIn content. Always respond with valid JSON.",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=200,
                temperature=0.3,
            )
            content = response.choices[0].message.content.strip()
            return json.loads(content)
        except Exception:
            return {"themes": [], "tone": "", "interests": [], "topics": []}

    def research_batch(
        self,
        leads: list[tuple[Contact, Optional[Company]]],
        linkedin_data: Optional[dict[str, list[str]]] = None,
        news_data: Optional[dict[str, list[str]]] = None,
    ) -> list[Contact]:
        """
        Research multiple contacts.

        Args:
            leads: List of (contact, company) tuples
            linkedin_data: Optional dict mapping email/domain to LinkedIn posts
            news_data: Optional dict mapping domain to news articles

        Returns:
            List of researched contacts
        """
        researched = []
        for contact, company in leads:
            linkedin_posts = None
            news_articles = None

            if linkedin_data:
                # Try email first, then domain
                linkedin_posts = (
                    linkedin_data.get(contact.email)
                    or linkedin_data.get(contact.linkedin_url)
                    or linkedin_data.get(contact.company_domain)
                )

            if news_data and contact.company_domain:
                news_articles = news_data.get(contact.company_domain)

            researched_contact = self.research_contact(
                contact, company, linkedin_posts, news_articles
            )
            researched.append(researched_contact)

        return researched
