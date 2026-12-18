"""List services, groups and promotions with the async client."""

import asyncio

from unitysvc_sellers import AsyncClient


async def main(client: AsyncClient) -> None:
    services, groups, promotions = await asyncio.gather(
        client.services.list(limit=50),
        client.groups.list(limit=50),
        client.promotions.list(limit=50),
    )
    for service in services:  # the current page; next_page() is awaited
        print(service.name, service.status)
    for group in groups:
        print(group.name)
    for promotion in promotions:
        print(promotion.name)

    async for service in client.services.iter_all(status="active"):
        print(service.name)


async def run() -> None:
    async with AsyncClient.from_env() as client:
        await main(client)


if __name__ == "__main__":
    asyncio.run(run())
