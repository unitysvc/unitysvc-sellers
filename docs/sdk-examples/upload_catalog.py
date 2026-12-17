"""Upload the catalog in the current folder, and fail if anything fails. For CI."""

from unitysvc_sellers import Client


def progress(kind: str, status: str, name: str, detail: str = "") -> None:
    print(f"{kind}: {name} [{status}] {detail}")


def main(client: Client) -> None:
    services = client.upload(".", on_progress=progress)  # left as drafts
    groups = client.upload_groups(".", on_progress=progress)  # ./groups/
    promotions = client.upload_promotions(".", on_progress=progress)  # ./promotions/

    print(f"services:   {services.services.success}/{services.services.total}")
    print(f"groups:     {groups.success}/{groups.total}")
    print(f"promotions: {promotions.success}/{promotions.total}")
    for note in services.notes:
        print("note:", note)

    errors = [*services.services.errors, *groups.errors, *promotions.errors]
    for error in errors:
        print("FAILED", error.get("file", "?"), error.get("error"))
    if services.total_failed or groups.failed or promotions.failed:
        raise SystemExit(1)


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
