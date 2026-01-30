# Contributing to Waterfall GTM

Thanks for your interest in contributing! Here's how to get started.

## Development Setup

1. Fork and clone the repository
2. Create a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate
   ```
3. Install dev dependencies:
   ```bash
   pip install -r requirements.txt
   pip install -e ".[dev]"
   ```

## Running Tests

```bash
pytest tests/ -v
```

## Code Style

- Use [ruff](https://github.com/astral-sh/ruff) for linting
- Follow PEP 8 conventions
- Add type hints to function signatures
- Keep functions focused and under 50 lines when possible

Run the linter:
```bash
ruff check .
```

## Adding a New Enricher

1. Create a new file in `enrichers/` (e.g., `enrichers/newprovider.py`)
2. Inherit from `BaseEnricher`:
   ```python
   from .base import BaseEnricher

   class NewProviderEnricher(BaseEnricher):
       name = "newprovider"
       base_url = "https://api.newprovider.com"

       def enrich_company(self, domain: str) -> CompanyEnrichmentResult:
           # Implementation
           pass

       def enrich_contact(self, first_name, last_name, domain, company_name=None) -> ContactEnrichmentResult:
           # Implementation
           pass
   ```
3. Add to `enrichers/__init__.py`
4. Add to `config.yaml` waterfall configuration
5. Add tests in `tests/test_enrichers.py`

## Pull Request Process

1. Create a feature branch: `git checkout -b feature/your-feature`
2. Make your changes
3. Run tests: `pytest tests/ -v`
4. Run linter: `ruff check .`
5. Commit with a clear message
6. Push and open a PR

## Reporting Issues

When reporting bugs, please include:
- Python version
- OS
- Steps to reproduce
- Expected vs actual behavior
- Any error messages

## Feature Requests

Open an issue with:
- Clear description of the feature
- Use case / why it's needed
- Any implementation ideas (optional)

## Questions?

Open a discussion or issue - happy to help!
