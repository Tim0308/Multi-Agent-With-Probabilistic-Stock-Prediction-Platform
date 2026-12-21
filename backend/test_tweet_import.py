"""Exercise tweet imports without API keys, network access or a database."""
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import MagicMock, patch

import httpx

# Keep this test independent of database startup, Reddit and model weights.
with patch.dict(sys.modules, {name: MagicMock() for name in
                              ("asyncpg", "asyncpraw", "db.connection", "reddit_config")}):
    from api import sentiment_routes as routes
    from utils.datafeed_utils import sentiment_data as data


class TweetImportTest(unittest.IsolatedAsyncioTestCase):
    async def test_shutdown_skips_queued_days_but_keeps_finished_work(self):
        # Two stocks x 60 days crosses the 100-job batch boundary.
        async def search(url, **kwargs):
            if kwargs["params"]["query"].startswith("$ABC since:2025-01-01 "):
                return httpx.Response(200, json={"tweets": []})
            return httpx.Response(410, json={"code": "service_discontinued"})

        with (patch.dict(data.os.environ, TWITTER_API_KEY="offline"),
              patch.object(data, "get_pg_pool") as pool,
              patch.object(data.httpx.AsyncClient, "get", side_effect=search) as get,
              patch.object(routes, "universe", {"stocks": ["ABC", "XYZ"]}),
              redirect_stdout(StringIO())):
            result = await routes.twt_fetch_all_stocks("2025-01-01", "2025-03-02")
        self.assertEqual(get.await_count, 2)
        self.assertEqual(result["code"], "service_discontinued")
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["successful_chunks"], 1)
        self.assertEqual(result["failed_chunks"], 1)
        self.assertEqual(result["skipped_chunks"], 118)
        self.assertEqual(result["stocks_processed"], ["ABC"])
        pool.return_value.acquire.assert_not_called()

    async def test_unrelated_410_does_not_stop_other_stocks(self):
        responses = [httpx.Response(410, text="gone"), httpx.Response(200, json={"tweets": []})]
        with (patch.dict(data.os.environ, TWITTER_API_KEY="offline"),
              patch.object(data, "get_pg_pool"),
              patch.object(data.httpx.AsyncClient, "get", side_effect=responses),
              patch.object(routes, "universe", {"stocks": ["ABC", "XYZ"]}),
              redirect_stdout(StringIO())):
            result = await routes.twt_fetch_all_stocks("2025-01-01", "2025-01-02")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["successful_chunks"], 1)
        self.assertEqual(result["failed_chunks"], 1)
        self.assertNotIn("skipped_chunks", result)
