"""Store, replace and delete a secret. Values are never returned."""

import os

from unitysvc_sellers import Client

NAME = "SDK_EXAMPLE_KEY"  # replaced, then deleted: use a name you do not need


def main(client: Client) -> None:
    # set() creates the secret, or replaces its value.
    client.secrets.set(NAME, os.environ.get("SDK_EXAMPLE_VALUE", "example-value"))

    for secret in client.secrets.list().data:  # up to 100; page with skip=
        print(secret.name, secret.created_at, secret.last_used_at)

    print(client.secrets.get(NAME).updated_at)  # metadata only

    client.secrets.set(NAME, "rotated-value")
    client.secrets.delete(NAME)  # services that use a deleted secret stop working


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
