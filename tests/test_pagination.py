import unittest
from unittest.mock import AsyncMock, patch

from src.services.openalex.client import OpenAlexUpstreamError
from src.services.openalex.works import (
    WORKS_PER_PAGE,
    WorkResultSetTooLargeError,
    _fetch_work_results,
)


def _raw_work(page: int) -> dict:
    return {
        "id": f"https://openalex.org/W{page}",
        "authorships": [],
    }


class WorkPaginationTests(unittest.IsolatedAsyncioTestCase):
    async def test_supported_result_set_fetches_every_page(self):
        async def fetch(_path, *, params, **_kwargs):
            page = params["page"]
            return {
                "meta": {"count": 201},
                "results": [_raw_work(page)],
            }

        with patch(
            "src.services.openalex.works.openalex_get_json",
            new=AsyncMock(side_effect=fetch),
        ) as mocked:
            results, total_count, truncated = await _fetch_work_results("cites:W1", False)

        self.assertEqual(total_count, 201)
        self.assertFalse(truncated)
        self.assertEqual({work["id"] for work in results}, {f"https://openalex.org/W{i}" for i in range(1, 4)})
        self.assertEqual({call.kwargs["params"]["page"] for call in mocked.await_args_list}, {1, 2, 3})
        self.assertTrue(
            all(call.kwargs["params"]["per_page"] == WORKS_PER_PAGE for call in mocked.await_args_list)
        )

    async def test_oversized_exact_result_fails_before_fetching_more_pages(self):
        response = {
            "meta": {"count": 10_001},
            "results": [_raw_work(1)],
        }
        with patch(
            "src.services.openalex.works.openalex_get_json",
            new=AsyncMock(return_value=response),
        ) as mocked:
            with self.assertLogs("s_index.openalex", level="WARNING"):
                with self.assertRaises(WorkResultSetTooLargeError) as raised:
                    await _fetch_work_results("cites:W1", False)

        self.assertEqual(raised.exception.error_code, "result_set_too_large")
        self.assertEqual(raised.exception.total_count, 10_001)
        self.assertEqual(raised.exception.max_results, 10_000)
        mocked.assert_awaited_once()

    async def test_browse_result_can_be_explicitly_truncated(self):
        async def fetch(_path, *, params, **_kwargs):
            page = params["page"]
            return {
                "meta": {"count": 250},
                "results": [_raw_work(page)],
            }

        with patch(
            "src.services.openalex.works.openalex_get_json",
            new=AsyncMock(side_effect=fetch),
        ):
            with self.assertLogs("s_index.openalex", level="WARNING"):
                results, total_count, truncated = await _fetch_work_results(
                    "cites:W1",
                    False,
                    max_pages=2,
                    allow_truncated=True,
                )

        self.assertEqual(total_count, 250)
        self.assertTrue(truncated)
        self.assertEqual(len(results), 2)

    async def test_missing_total_count_is_an_upstream_error(self):
        with patch(
            "src.services.openalex.works.openalex_get_json",
            new=AsyncMock(return_value={"meta": {}, "results": []}),
        ):
            with self.assertRaises(OpenAlexUpstreamError):
                await _fetch_work_results("cites:W1", False)


if __name__ == "__main__":
    unittest.main()
