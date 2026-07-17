import asyncio
from typing import Any, Awaitable


async def gather_cancelling(*aws: Awaitable[Any]) -> list[Any]:
    """Like asyncio.gather, but cancels the surviving siblings when one fails.

    Plain gather propagates the first exception while leaving the other
    awaitables running. Every caller here fans out OpenAlex requests, so each
    abandoned sibling would keep consuming the shared rate-limit slots and
    daily credit budget after the caller has already returned an error.
    """
    tasks = [asyncio.ensure_future(aw) for aw in aws]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            task.cancel()
        # Wait for the cancellations to settle; otherwise the tasks would
        # emit "exception was never retrieved" warnings mid-request.
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
