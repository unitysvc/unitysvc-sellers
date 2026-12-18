"""Handle enrollments concurrently: one key and one customer client per job."""

import asyncio

from unitysvc import AsyncClient as AsyncCustomerClient

from unitysvc_sellers import AsyncClient

SERVICE_NAME = "acme/digest"


async def handle(client: AsyncClient, enrollment_id: str, limit: asyncio.Semaphore) -> None:
    async with limit:
        try:
            async with client.enrollments.lease_key(enrollment_id) as credential:
                async with AsyncCustomerClient(api_key=credential.apikey) as customer:
                    response = await customer.dispatch("me/profile", method="GET")
                    response.raise_for_status()
                    print(enrollment_id, response.json()["profile"])
        except Exception as error:  # a failing task would cancel the whole TaskGroup
            print(enrollment_id, error)


async def main(client: AsyncClient) -> None:
    limit = asyncio.Semaphore(8)
    jobs = []
    async for svc in client.services.iter_all(name=SERVICE_NAME):
        if svc.name != SERVICE_NAME:
            continue
        async with asyncio.TaskGroup() as group:
            async for enrollment in client.enrollments.iter_all(service_id=svc.id, status="active"):
                jobs.append(group.create_task(handle(client, str(enrollment.id), limit)))
    if not jobs:
        print(f"no active enrollment in a service named {SERVICE_NAME}")


async def run() -> None:
    async with AsyncClient.from_env() as client:
        await main(client)


if __name__ == "__main__":
    asyncio.run(run())
