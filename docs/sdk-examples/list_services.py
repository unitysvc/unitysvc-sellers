"""List your services, page by page, and read one in full."""

from unitysvc_sellers import Client
from unitysvc_sellers.services import ServiceList


def main(client: Client) -> None:
    # One page at a time.
    page: ServiceList | None = client.services.list(limit=100)
    while page is not None:
        for svc in page:
            print(svc.id, svc.name, svc.status)
        page = page.next_page()  # None after the last page

    # Or let the SDK follow the pages.
    active = list(client.services.iter_all(status="active"))
    if not active:
        print("no active service")
        return

    # get() returns the full record. Its fields are service_id and service_name.
    detail = client.services.get(active[0].id)
    print(detail.service_id, detail.service_name, detail.status)
    for interface in detail.interfaces:
        print("  interface:", interface.name, interface.base_url)
    for document in detail.documents:
        print("  document:", document.id, document.title, document.category)


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
