import asyncio
import gc
import os
import unittest
from unittest.mock import AsyncMock, patch

from src.api.routes.openalex.works import get_work_citations
from src.config.settings import Settings
from src.models.work import Work
from src.services.openalex.sampling import (
    get_orcid_sample,
    get_random_id_sample_unfiltered,
)
from src.services.openalex.works import CitingWorksPage
from src.services.s_index.calculator import (
    _coalesce_calculation,
    _inflight_calculations,
)
from src.utils.csv import construct_csv


class CleanupRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def test_cited_by_response_labels_partial_results(self):
        page = CitingWorksPage(
            works=[Work(id="W1", doi=None, title="One", type="article", authors=[])],
            total_count=1_500,
            truncated=True,
        )
        with patch(
            "src.api.routes.openalex.works.get_citing_works_page_openalex",
            new=AsyncMock(return_value=page),
        ):
            response = await get_work_citations("W0")

        self.assertEqual(response["num_works"], 1)
        self.assertEqual(response["returned_count"], 1)
        self.assertEqual(response["total_count"], 1_500)
        self.assertTrue(response["truncated"])

    async def test_cancelled_waiter_does_not_leave_an_unobserved_task_failure(self):
        contexts = []
        loop = asyncio.get_running_loop()
        previous_handler = loop.get_exception_handler()
        loop.set_exception_handler(lambda _loop, context: contexts.append(context))

        async def fail_later():
            await asyncio.sleep(0.01)
            raise RuntimeError("expected test failure")

        key = ("test-cancelled-waiter",)
        try:
            with self.assertLogs("s_index.calculator", level="ERROR"):
                waiter = asyncio.create_task(_coalesce_calculation(key, fail_later))
                await asyncio.sleep(0)
                waiter.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await waiter
                await asyncio.sleep(0.03)
            gc.collect()
            await asyncio.sleep(0)
        finally:
            loop.set_exception_handler(previous_handler)
            _inflight_calculations.pop(key, None)

        self.assertEqual(contexts, [])

    async def test_legacy_orcid_sampler_preserves_all_eligible_authors(self):
        sample = {
            "results": [
                {
                    "authorships": [
                        {
                            "author": {
                                "id": "https://openalex.org/A1",
                                "orcid": "https://orcid.org/0000-0001",
                                "display_name": "One",
                            },
                            "raw_author_name": "One",
                        },
                        {
                            "author": {
                                "id": "https://openalex.org/A2",
                                "orcid": "https://orcid.org/0000-0002",
                                "display_name": "Two",
                            },
                            "raw_author_name": "Two",
                        },
                    ]
                }
            ]
        }
        with patch(
            "src.services.openalex.sampling.get_sample_unfiltered",
            new=AsyncMock(return_value=sample),
        ):
            researchers = await get_orcid_sample()

        self.assertEqual({item["orcid"] for item in researchers}, {"0000-0001", "0000-0002"})

    async def test_legacy_id_sampler_keeps_team_size(self):
        sample = {
            "results": [
                {
                    "authorships": [
                        {
                            "author": {
                                "id": "https://openalex.org/A1",
                                "orcid": None,
                                "display_name": "One",
                            },
                            "raw_author_name": "One",
                        },
                        {
                            "author": {
                                "id": "https://openalex.org/A2",
                                "orcid": None,
                                "display_name": "Two",
                            },
                            "raw_author_name": "Two",
                        },
                    ]
                }
            ]
        }
        with (
            patch(
                "src.services.openalex.sampling.get_sample_unfiltered",
                new=AsyncMock(return_value=sample),
            ),
            patch("src.services.openalex.sampling.random.choice", return_value=sample["results"][0]["authorships"][0]),
        ):
            researchers = await get_random_id_sample_unfiltered()

        self.assertEqual(researchers[0]["openalex_id"], "A1")
        self.assertEqual(researchers[0]["team_size"], 2)

    async def test_csv_uses_union_of_row_fields(self):
        response = construct_csv([{"a": 1}, {"a": 2, "b": 3}])
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk.decode() if isinstance(chunk, bytes) else chunk)

        self.assertEqual("".join(chunks), "a,b\r\n1,\r\n2,3\r\n")


class SettingsTests(unittest.TestCase):
    def test_default_origins_allow_a_fresh_clone_to_start(self):
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings(_env_file=None)

        self.assertEqual(
            settings.allowed_origins,
            ["http://localhost:5173", "http://127.0.0.1:5173"],
        )


if __name__ == "__main__":
    unittest.main()
