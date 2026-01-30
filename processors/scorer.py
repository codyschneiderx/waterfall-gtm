from typing import Optional

from models.company import Company
from models.contact import Contact, Segment


class LeadScorer:
    """
    Score leads based on ICP fit and intent signals.
    Assigns segment based on total score.
    """

    def __init__(self, config: dict):
        """
        Initialize scorer with configuration.

        Args:
            config: Scoring configuration dict with icp, weights, and intent_bonus
        """
        self.icp = config.get("icp", {})
        self.weights = config.get("weights", {})
        self.intent_bonus = config.get("intent_bonus", {})
        self.segments = config.get("segments", {"high_touch": 80, "standard": 50})

    def score_lead(
        self,
        contact: Contact,
        company: Optional[Company] = None,
    ) -> Contact:
        """
        Score a lead and assign segment.

        Args:
            contact: Contact to score
            company: Optional company data for firmographic scoring

        Returns:
            Contact with updated scores and segment
        """
        icp_score = self._calculate_icp_score(company)
        intent_score = self._calculate_intent_score(company)

        contact.icp_score = icp_score
        contact.intent_score = intent_score
        contact.total_score = min(100, icp_score + intent_score)
        contact.segment = self._assign_segment(contact.total_score)

        return contact

    def _calculate_icp_score(self, company: Optional[Company]) -> float:
        """
        Calculate ICP fit score (0-100) based on firmographics.

        Scoring components:
        - Industry match (0-30 points)
        - Revenue fit (0-25 points)
        - Employee count fit (0-20 points)
        - Tech stack match (0-25 points)
        """
        if not company:
            return 0.0

        score = 0.0

        # Industry match
        industry_weight = self.weights.get("industry_match", 30)
        target_industries = self.icp.get("industries", [])
        if company.industry and target_industries:
            # Check for exact or partial match
            company_industry = company.industry.lower()
            for target in target_industries:
                if target.lower() in company_industry or company_industry in target.lower():
                    score += industry_weight
                    break
            else:
                # Partial credit for sub-industry match
                if company.sub_industry:
                    sub = company.sub_industry.lower()
                    for target in target_industries:
                        if target.lower() in sub or sub in target.lower():
                            score += industry_weight * 0.5
                            break

        # Revenue fit
        revenue_weight = self.weights.get("revenue_fit", 25)
        min_revenue = self.icp.get("min_revenue", 0)
        max_revenue = self.icp.get("max_revenue", float("inf"))
        if company.revenue is not None:
            if min_revenue <= company.revenue <= max_revenue:
                score += revenue_weight
            elif company.revenue < min_revenue:
                # Partial credit if close to minimum
                ratio = company.revenue / min_revenue if min_revenue > 0 else 0
                score += revenue_weight * min(ratio, 1) * 0.5
            else:
                # Above max - slight penalty but still interested
                score += revenue_weight * 0.3

        # Employee count fit
        employee_weight = self.weights.get("employee_fit", 20)
        min_employees = self.icp.get("min_employees", 0)
        max_employees = self.icp.get("max_employees", float("inf"))
        if company.employee_count is not None:
            if min_employees <= company.employee_count <= max_employees:
                score += employee_weight
            elif company.employee_count < min_employees:
                # Partial credit if close to minimum
                ratio = company.employee_count / min_employees if min_employees > 0 else 0
                score += employee_weight * min(ratio, 1) * 0.5
            else:
                # Above max - slight penalty but still interested
                score += employee_weight * 0.3

        # Tech stack match
        tech_weight = self.weights.get("tech_match", 25)
        required_tech = self.icp.get("required_tech", [])
        if company.tech_stack and required_tech:
            company_tech_lower = [t.lower() for t in company.tech_stack]
            matches = sum(
                1 for tech in required_tech
                if tech.lower() in company_tech_lower
            )
            if matches > 0:
                # Score based on percentage of required tech found
                match_ratio = matches / len(required_tech)
                score += tech_weight * match_ratio

        return round(score, 1)

    def _calculate_intent_score(self, company: Optional[Company]) -> float:
        """
        Calculate intent signal bonus (0-35 points typically).

        Intent signals:
        - Recent funding (0-15 points)
        - Hiring signals (0-10 points)
        - Job posting matches (0-10 points)
        """
        if not company:
            return 0.0

        score = 0.0

        # Recent funding bonus
        funding_bonus = self.intent_bonus.get("recent_funding", 15)
        if company.funding:
            if company.funding.last_round_amount:
                # Full bonus for significant funding
                if company.funding.last_round_amount >= 1_000_000:
                    score += funding_bonus
                else:
                    score += funding_bonus * 0.5

        # Hiring signals bonus
        hiring_bonus = self.intent_bonus.get("hiring_signals", 10)
        if company.hiring:
            if company.hiring.open_positions and company.hiring.open_positions >= 5:
                score += hiring_bonus
            elif company.hiring.open_positions and company.hiring.open_positions > 0:
                score += hiring_bonus * 0.5
            # Growth rate bonus
            if company.hiring.growth_rate and company.hiring.growth_rate > 10:
                score += hiring_bonus * 0.5

        # Job posting match bonus (would need additional data)
        job_bonus = self.intent_bonus.get("job_posting_match", 10)
        if company.hiring and company.hiring.departments_hiring:
            # Check for relevant departments
            relevant_depts = ["sales", "marketing", "growth", "revenue"]
            for dept in company.hiring.departments_hiring:
                if any(r in dept.lower() for r in relevant_depts):
                    score += job_bonus
                    break

        return round(score, 1)

    def _assign_segment(self, total_score: float) -> Segment:
        """
        Assign lead segment based on total score.

        - High touch: 80+ (high priority, personalized outreach)
        - Standard: 50-79 (regular cadence)
        - Nurture: <50 (long-term nurture)
        """
        high_touch_threshold = self.segments.get("high_touch", 80)
        standard_threshold = self.segments.get("standard", 50)

        if total_score >= high_touch_threshold:
            return Segment.HIGH_TOUCH
        elif total_score >= standard_threshold:
            return Segment.STANDARD
        else:
            return Segment.NURTURE

    def score_batch(
        self,
        leads: list[tuple[Contact, Optional[Company]]],
    ) -> list[Contact]:
        """
        Score multiple leads at once.

        Args:
            leads: List of (contact, company) tuples

        Returns:
            List of scored contacts
        """
        scored = []
        for contact, company in leads:
            scored_contact = self.score_lead(contact, company)
            scored.append(scored_contact)
        return scored

    def get_score_breakdown(
        self,
        contact: Contact,
        company: Optional[Company] = None,
    ) -> dict:
        """
        Get detailed breakdown of how a lead was scored.
        Useful for debugging and transparency.
        """
        breakdown = {
            "total_score": contact.total_score,
            "icp_score": contact.icp_score,
            "intent_score": contact.intent_score,
            "segment": contact.segment.value,
            "components": {},
        }

        if company:
            # Industry match
            target_industries = self.icp.get("industries", [])
            industry_matched = False
            if company.industry and target_industries:
                company_industry = company.industry.lower()
                for target in target_industries:
                    if target.lower() in company_industry:
                        industry_matched = True
                        break
            breakdown["components"]["industry"] = {
                "value": company.industry,
                "matched": industry_matched,
                "target": target_industries,
            }

            # Revenue fit
            min_rev = self.icp.get("min_revenue", 0)
            max_rev = self.icp.get("max_revenue", float("inf"))
            revenue_fit = (
                company.revenue is not None
                and min_rev <= company.revenue <= max_rev
            )
            breakdown["components"]["revenue"] = {
                "value": company.revenue,
                "fit": revenue_fit,
                "range": f"${min_rev:,} - ${max_rev:,}",
            }

            # Employee fit
            min_emp = self.icp.get("min_employees", 0)
            max_emp = self.icp.get("max_employees", float("inf"))
            employee_fit = (
                company.employee_count is not None
                and min_emp <= company.employee_count <= max_emp
            )
            breakdown["components"]["employees"] = {
                "value": company.employee_count,
                "fit": employee_fit,
                "range": f"{min_emp} - {max_emp}",
            }

            # Tech match
            required_tech = self.icp.get("required_tech", [])
            matched_tech = []
            if company.tech_stack and required_tech:
                company_tech_lower = [t.lower() for t in company.tech_stack]
                matched_tech = [
                    tech for tech in required_tech
                    if tech.lower() in company_tech_lower
                ]
            breakdown["components"]["tech_stack"] = {
                "found": company.tech_stack[:10] if company.tech_stack else [],
                "matched": matched_tech,
                "required": required_tech,
            }

            # Intent signals
            breakdown["components"]["intent"] = {
                "has_funding": company.funding is not None,
                "hiring": company.hiring.open_positions if company.hiring else 0,
            }

        return breakdown
