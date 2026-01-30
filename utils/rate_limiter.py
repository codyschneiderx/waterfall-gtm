import asyncio
import time
from collections import defaultdict
from threading import Lock
from typing import Optional

from aiolimiter import AsyncLimiter


class RateLimiter:
    """
    Rate limiter for API calls with support for both sync and async usage.
    Tracks requests per provider and enforces configured limits.
    """

    def __init__(self, config: Optional[dict] = None):
        """
        Initialize rate limiter with configuration.

        Args:
            config: Dict mapping provider names to rate limit settings.
                   Example: {"apollo": {"requests_per_minute": 100}}
        """
        self.config = config or {}
        self._sync_locks: dict[str, Lock] = defaultdict(Lock)
        self._sync_last_request: dict[str, float] = defaultdict(float)
        self._sync_request_counts: dict[str, list[float]] = defaultdict(list)
        self._async_limiters: dict[str, AsyncLimiter] = {}

        # Initialize async limiters
        for provider, settings in self.config.items():
            rpm = settings.get("requests_per_minute", 60)
            # AsyncLimiter takes (max_rate, time_period)
            self._async_limiters[provider] = AsyncLimiter(rpm, 60)

    def get_limit(self, provider: str) -> int:
        """Get the requests per minute limit for a provider."""
        settings = self.config.get(provider, {})
        return settings.get("requests_per_minute", 60)

    def wait_if_needed(self, provider: str) -> None:
        """
        Synchronous rate limiting. Blocks if rate limit would be exceeded.

        Args:
            provider: Name of the API provider
        """
        rpm_limit = self.get_limit(provider)
        min_interval = 60.0 / rpm_limit  # Minimum seconds between requests

        with self._sync_locks[provider]:
            now = time.time()

            # Clean old timestamps (older than 60 seconds)
            self._sync_request_counts[provider] = [
                ts for ts in self._sync_request_counts[provider]
                if now - ts < 60
            ]

            # Check if we're at the limit
            if len(self._sync_request_counts[provider]) >= rpm_limit:
                # Wait until oldest request is more than 60 seconds old
                oldest = self._sync_request_counts[provider][0]
                wait_time = 60 - (now - oldest) + 0.1  # Small buffer
                if wait_time > 0:
                    time.sleep(wait_time)
                    now = time.time()
                    # Clean again after waiting
                    self._sync_request_counts[provider] = [
                        ts for ts in self._sync_request_counts[provider]
                        if now - ts < 60
                    ]

            # Ensure minimum interval between requests
            last_request = self._sync_last_request[provider]
            if last_request > 0:
                elapsed = now - last_request
                if elapsed < min_interval:
                    time.sleep(min_interval - elapsed)
                    now = time.time()

            # Record this request
            self._sync_request_counts[provider].append(now)
            self._sync_last_request[provider] = now

    async def wait_if_needed_async(self, provider: str) -> None:
        """
        Asynchronous rate limiting. Awaits if rate limit would be exceeded.

        Args:
            provider: Name of the API provider
        """
        if provider not in self._async_limiters:
            rpm_limit = self.get_limit(provider)
            self._async_limiters[provider] = AsyncLimiter(rpm_limit, 60)

        await self._async_limiters[provider].acquire()

    def get_stats(self, provider: str) -> dict:
        """
        Get current rate limit stats for a provider.

        Returns:
            Dict with requests_last_minute, limit, and utilization
        """
        now = time.time()

        # Clean old timestamps
        self._sync_request_counts[provider] = [
            ts for ts in self._sync_request_counts[provider]
            if now - ts < 60
        ]

        requests_last_minute = len(self._sync_request_counts[provider])
        limit = self.get_limit(provider)

        return {
            "provider": provider,
            "requests_last_minute": requests_last_minute,
            "limit": limit,
            "utilization": requests_last_minute / limit if limit > 0 else 0,
            "available": limit - requests_last_minute,
        }

    def get_all_stats(self) -> dict[str, dict]:
        """Get stats for all configured providers."""
        return {
            provider: self.get_stats(provider)
            for provider in self.config.keys()
        }

    def reset(self, provider: Optional[str] = None) -> None:
        """
        Reset rate limit tracking.

        Args:
            provider: Specific provider to reset, or None for all
        """
        if provider:
            self._sync_request_counts[provider] = []
            self._sync_last_request[provider] = 0
        else:
            self._sync_request_counts.clear()
            self._sync_last_request.clear()


class RateLimitedClient:
    """
    Wrapper that adds rate limiting to any HTTP client.
    """

    def __init__(
        self,
        rate_limiter: RateLimiter,
        provider: str,
    ):
        self.rate_limiter = rate_limiter
        self.provider = provider

    def __enter__(self):
        self.rate_limiter.wait_if_needed(self.provider)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass

    async def __aenter__(self):
        await self.rate_limiter.wait_if_needed_async(self.provider)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass


def rate_limited(rate_limiter: RateLimiter, provider: str):
    """
    Decorator to add rate limiting to a function.

    Usage:
        @rate_limited(limiter, "apollo")
        def call_apollo_api():
            ...
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            rate_limiter.wait_if_needed(provider)
            return func(*args, **kwargs)
        return wrapper
    return decorator


def rate_limited_async(rate_limiter: RateLimiter, provider: str):
    """
    Decorator to add rate limiting to an async function.

    Usage:
        @rate_limited_async(limiter, "apollo")
        async def call_apollo_api():
            ...
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            await rate_limiter.wait_if_needed_async(provider)
            return await func(*args, **kwargs)
        return wrapper
    return decorator
