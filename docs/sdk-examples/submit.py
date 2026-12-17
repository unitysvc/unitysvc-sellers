"""Test an uploaded draft through the gateway, then submit it for review."""

from unitysvc_sellers import Client

SERVICE_NAME = "acme/chat-api"


def main(client: Client) -> None:
    found = False
    for svc in client.services.iter_all(name=SERVICE_NAME):
        # The name filter also matches longer names, so compare exactly.
        if svc.name != SERVICE_NAME or svc.status not in ("draft", "rejected"):
            continue
        found = True

        # Works on a draft too; the service keeps its status.
        result = svc.run_tests(force=True, timeout=900)
        for row in result.results:
            print(row.status, row.document_title, row.interface_name, row.outcome or "")
        for link in result.links:
            print("ok" if link.ok else "unreachable", link.url)
        print(f"passed: {result.success_count}  failed: {result.fail_count}")

        if not result.passed:
            raise SystemExit(f"tests did not pass: {result.outcome or result.status}")
        print(svc.submit().message)
    if not found:
        print(f"no draft or rejected service named {SERVICE_NAME}")


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
