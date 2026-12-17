"""Post to your own room, read its settings, and change a chat room you own."""

from unitysvc_sellers import Client

CHAT_ROOM = "SDK example"  # name of a chat room you own; its description is replaced


def main(client: Client) -> None:
    room = client.rooms.get("me")  # by UUID or handle
    # client_message_id makes a retry post nothing new.
    client.rooms.post("me", body="Hello from the SDK", client_message_id="sdk-example-1")

    print("keeps messages (seconds):", room.retention_seconds, "forever:", room.keep_forever)
    print("at most:", room.max_retention_seconds, "owner may change:", room.owner_sets_retention)

    for member in client.rooms.members(str(room.id)).data:
        print(member.name, member.role)
    delivery = client.rooms.delivery(str(room.id))
    print([connector.name for connector in delivery.connectors], delivery.can_edit)

    # Owner settings. Omitted fields are unchanged.
    for chat in client.rooms.list(kind="chat").data:
        if chat.name == CHAT_ROOM and chat.can_manage:
            client.rooms.update(str(chat.id), description="Contact **our support team** here.")
            break
    else:
        print(f"no chat room of yours named {CHAT_ROOM!r}")


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
