"""Read one document of a service, then run it, or skip or unskip it."""

from unitysvc_sellers import Client

SERVICE_NAME = "acme/chat-api"
TITLE = "Code example"  # the document's title in your spec
# None runs the document. "skip" skips it; "pending" unskips it, which also
# forgets its recorded runs.
CHANGE: str | None = None


def main(client: Client) -> None:
    for svc in client.services.iter_all(name=SERVICE_NAME):
        if svc.name != SERVICE_NAME:
            continue
        for item in client.services.get(svc.id).documents:
            if item.title != TITLE:
                continue
            document = client.documents.get(item.id)
            print(document.title, document.mime_type, (document.file_content or "")[:200])
            if CHANGE is None:
                # Queue a run on the platform, through the gateway.
                run = client.documents.execute(item.id, force=True, service_id=svc.id)
                print(run.status, run.message)
            else:
                print(client.documents.update_test(item.id, {"status": CHANGE}).message)
            return
    print(f"no document {TITLE!r} on a service named {SERVICE_NAME}")


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
