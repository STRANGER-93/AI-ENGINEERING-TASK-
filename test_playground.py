import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from api import app, origins
from rate_limiter import SlidingWindowRateLimiter


class PlaygroundTests(unittest.TestCase):
    def test_origin_allowlist(self):
        client = TestClient(app)
        for origin, expected in [(origins[0], 200), ("https://unknown.invalid", 400)]:
            response = client.options("/triage", headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            })
            self.assertEqual(response.status_code, expected)

    @patch("api.write_request_log")
    @patch("api.triage_rate_limiter", SlidingWindowRateLimiter(5))
    @patch("api.daily_limiter", SlidingWindowRateLimiter(1, 86400))
    def test_daily_cap(self, log):
        client = TestClient(app)
        ticket = dict(ticket_id="demo", subject="Help", body="I need a human agent")
        headers = {"Origin": origins[0]}
        self.assertEqual(client.post("/triage", json=ticket, headers=headers).status_code, 200)
        response = client.post("/triage", json=ticket, headers=headers)
        self.assertEqual(response.status_code, 429)
        self.assertGreater(int(response.headers["Retry-After"]), 86000)
        self.assertIn("Retry-After", response.headers["Access-Control-Expose-Headers"])
        self.assertEqual(log.call_count, 2)
