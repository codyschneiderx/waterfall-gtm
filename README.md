# Sign up for [Graphed.com](https://graphed.com)

## AI Data Analyst for GTM Teams

Get the insights your GTM team needs to grow your business faster. No technical skills required. Up and running in a day.

[![Graphed.com Screenshot](assets/graphed-screenshot.png)](https://graphed.com)

## Your Full Stack AI Data Analyst

- Managed data pipeline and warehouse
- Ontology (semantic layer / knowledge graph)
- Data visualization / analytics notebooks
    - Build charts, dashboards, reports and ask your data questions

Get started for free - [Graphed.com](https://graphed.com)

---

# Waterfall GTM

A Python-based lead enrichment system that cascades through multiple data providers, applies AI personalization, scores leads, and syncs to HubSpot.

## How It Works

```
Input (CSV)
    ↓
┌─────────────────────────────────────┐
│  COMPANY ENRICHMENT (waterfall)     │
│  Apollo → Clearbit → ZoomInfo       │
│  • Firmographics                    │
│  • Technographics                   │
│  • Signals (funding, hiring)        │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  CONTACT ENRICHMENT (waterfall)     │
│  Apollo → Hunter → Prospeo →        │
│  Dropcontact                        │
│  • Work email                       │
│  • Mobile                           │
│  • LinkedIn URL                     │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  EMAIL VERIFICATION                 │
│  ZeroBounce                         │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  SCORING                            │
│  ICP fit (0-100) + intent bonus     │
│  → high_touch / standard / nurture  │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  AI RESEARCH & MESSAGING            │
│  • Trigger event detection          │
│  • Personalized icebreakers         │
│  • Email variants by segment        │
│  • LinkedIn connection messages     │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  HUBSPOT SYNC                       │
│  Create/update contacts + companies │
└─────────────────────────────────────┘
    ↓
Output (enriched CSV + HubSpot)
```

The **waterfall** approach tries each data provider in order and stops when data is found (or optionally merges from multiple sources). This reduces API costs since you only call fallback providers when the primary one fails.

## Installation

```bash
# Clone the repository
git clone https://github.com/codyschneiderx/waterfall-gtm.git
cd waterfall-gtm

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Configuration

1. Copy the environment template:
```bash
cp .env.example .env
```

2. Add your API keys to `.env`:
```
APOLLO_API_KEY=your_key_here
CLEARBIT_API_KEY=your_key_here
HUNTER_API_KEY=your_key_here
ZEROBOUNCE_API_KEY=your_key_here
HUBSPOT_API_KEY=your_key_here
OPENAI_API_KEY=your_key_here
```

3. Customize `config.yaml` for your ICP:
```yaml
scoring:
  icp:
    industries: ["SaaS", "Technology"]
    min_revenue: 1000000
    max_revenue: 100000000
    min_employees: 50
    max_employees: 1000
    required_tech: ["Salesforce", "HubSpot"]
```

## Usage

### Basic Usage

```bash
python main.py leads.csv
```

This will:
- Read leads from `leads.csv`
- Enrich through configured providers
- Score and segment leads
- Generate AI messaging
- Sync to HubSpot
- Output `enriched_<timestamp>.csv`

### Input CSV Format

Required columns:
- `first_name`
- `last_name`
- `domain` (company domain, e.g., "acme.com")

Optional columns:
- `company_name`

Example:
```csv
first_name,last_name,domain,company_name
John,Smith,salesforce.com,Salesforce
Jane,Doe,hubspot.com,HubSpot
```

### CLI Options

```bash
python main.py leads.csv [OPTIONS]

Options:
  -o, --output PATH       Output file path (default: enriched_<timestamp>.csv)
  -c, --config PATH       Config file path (default: config.yaml)
  -n, --limit INT         Limit number of leads to process
  --skip-company          Skip company enrichment
  --skip-ai               Skip AI research and messaging
  --skip-verify           Skip email verification
  --skip-hubspot          Skip HubSpot sync
  --value-prop TEXT       Your value proposition for messaging
  --sender-name TEXT      Sender name for generated emails
  --sender-company TEXT   Sender company name
```

### Examples

Process 10 leads without HubSpot sync:
```bash
python main.py leads.csv --limit 10 --skip-hubspot
```

Generate messaging with custom value prop:
```bash
python main.py leads.csv \
  --value-prop "We help sales teams automate outreach" \
  --sender-name "Alex" \
  --sender-company "Acme Corp"
```

Quick enrichment without AI:
```bash
python main.py leads.csv --skip-ai -o quick_enriched.csv
```

## Supported Data Providers

### Company Enrichment
| Provider | Data | Notes |
|----------|------|-------|
| Apollo | Firmographics, technographics, funding, hiring | Best coverage |
| Clearbit | Firmographics, technographics | Good for tech companies |
| ZoomInfo | Firmographics, contacts | Enterprise-only |

### Contact Enrichment
| Provider | Data | Notes |
|----------|------|-------|
| Apollo | Email, phone, title, LinkedIn | Best for US contacts |
| Hunter | Email | Email patterns |
| Prospeo | Email, phone | Good international coverage |
| Dropcontact | Email, phone | GDPR-compliant, good for EU |

### Email Verification
| Provider | Notes |
|----------|-------|
| ZeroBounce | Validates deliverability, catches spam traps |

## Scoring

Leads are scored 0-100 based on:

**ICP Fit (0-100 points)**
- Industry match (30 pts)
- Revenue fit (25 pts)
- Employee count fit (20 pts)
- Tech stack match (25 pts)

**Intent Bonus (0-35 points)**
- Recent funding (15 pts)
- Hiring signals (10 pts)
- Relevant job postings (10 pts)

**Segments**
- `high_touch` (80+): High priority, custom outreach
- `standard` (50-79): Regular cadence
- `nurture` (<50): Long-term nurture

## Output

The enriched CSV includes:
- All contact details (email, phone, LinkedIn, etc.)
- Company firmographics and technographics
- Scores and segment
- AI-generated icebreaker
- AI-generated email variants (up to 3)
- AI-generated LinkedIn message
- Trigger events detected
- HubSpot IDs (if synced)

## Running Tests

```bash
pytest tests/ -v
```

## Estimated API Costs

Per 1,000 leads (varies by plan):

| API | Approx Cost |
|-----|-------------|
| Apollo | ~$50 |
| Clearbit | ~$100 |
| Hunter | ~$30 |
| Prospeo | ~$20 |
| Dropcontact | ~$40 |
| ZeroBounce | ~$15 |
| OpenAI GPT-4 | ~$10-20 |

The waterfall reduces costs since fallback APIs are only called when the primary fails.

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.
