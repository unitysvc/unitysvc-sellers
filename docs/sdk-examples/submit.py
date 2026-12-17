"""Test an uploaded draft through the gateway, then submit it for review."""

from unitysvc_sellers import Client

SERVICE_NAME = "acme/chat-api"


def main(client: Client) -> None:
    for svc in client.services.iter_all(name=SERVICE_NAME):
        # The name filter also matches longer names, so compare exactly.
        if svc.name != SERVICE_NAME or svc.status not in ("draft", "rejected"):
            continue

        # Make it routable (status "pending", no tests), then test it.
        svc.mark_pending()
        try:
            result = svc.run_tests(force=True, timeout=900)
        finally:
            # submit() takes a draft, rejected or suspended service, not a pending one.
            svc.update({"status": "draft"})
        for row in result.results:
            print(row.status, row.document_title, row.interface_name, row.outcome or "")
        for link in result.links:
            print("ok" if link.ok else "unreachable", link.url)
        print(f"passed: {result.success_count}  failed: {result.fail_count}")

        if not result.passed:
            raise SystemExit(f"tests did not pass: {result.outcome or result.status}")
        print(svc.submit().message)


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
