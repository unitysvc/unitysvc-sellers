"""Create, change and delete a service group."""

from unitysvc_sellers import Client


def main(client: Client) -> None:
    # Creates the group, or updates the one with this name.
    group = client.groups.upsert(
        {
            "name": "sdk-example-group",
            "display_name": "SDK example",
            "membership_rules": {"expression": "service_type == 'llm'"},
        }
    )
    print(group.id, group.name, group.status)

    for other in client.groups.iter_all():
        print(other.name, other.display_name)

    group.update({"display_name": "SDK example (renamed)"})
    group = group.refresh()
    print(group.display_name)

    group.delete()  # only draft and private groups can be deleted


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
