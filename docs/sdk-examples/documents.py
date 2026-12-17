"""Read a service's documents, run its code examples, and skip one."""

from unitysvc_sellers import Client

SERVICE_NAME = "acme/chat-api"


def main(client: Client) -> None:
    for svc in client.services.iter_all(name=SERVICE_NAME):
        if svc.name != SERVICE_NAME:
            continue
        for item in client.services.get(svc.id).documents:
            if item.category != "code_example":
                continue
            document = client.documents.get(item.id)
            print(document.title, document.mime_type, (document.file_content or "")[:200])

            # Run it on the platform, through the gateway.
            run = client.documents.execute(item.id, force=True, service_id=svc.id)
            print(run.status, run.message)

            # Skip it, then undo. Unskipping forgets the document's recorded runs.
            client.documents.update_test(item.id, {"status": "skip"})
            client.documents.update_test(item.id, {"status": "pending"})


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
