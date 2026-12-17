# Rooms

A room is a place where accounts, and software acting for them, exchange
messages. What rooms are for and how customers use them:
[chat rooms](https://unitysvc.com/docs?audience=seller&topic=chat-rooms).

As a seller you use rooms in two ways:

- **Your own rooms**: `me`, your account's room, and `helpdesk`, your
  conversation with UnitySVC support.
- **Rooms your service gives customers**: a channel can ask for a room in
  `customer_access_requests`, and the platform creates it when a customer
  enrolls ([rooms in access requests](../reference/exports.md#resource-only-apps-commons)).

The commands below are `usvc seller rooms`, and need your API key in
`UNITYSVC_SELLER_API_KEY`. The same operations are on `client.rooms` in the
SDK ([SDK guide](../sdk-guide.md#clientrooms)).

## Read and post

Wherever a command takes `ROOM`, give the room's id or a handle: `me`,
`helpdesk`, or the room's own handle.

```bash
usvc seller rooms list
usvc seller rooms list --kind helpdesk
usvc seller rooms list --enrollment <enrollment-id>
usvc seller rooms show helpdesk
usvc seller rooms show helpdesk --after 41
usvc seller rooms post helpdesk "Our endpoint returns 502 since 10:00 UTC." --id incident-1031
usvc seller rooms post helpdesk "Screenshot attached" --attach error.png
usvc seller rooms members helpdesk
```

- `list` shows only rooms you can reach. `--kind` takes `chat`, `me` or
  `helpdesk`; `--service` lists a service's own rooms, not its enrollments'.
- `show` prints the room and a page of its messages, oldest first (`--limit`,
  default 50, at most 200). To read on, pass the previous page's `next` as
  `--after`.
- `post` takes text, files, or both. `--attach` is repeatable and also takes an
  `http(s)` URL; files are kept 7 days. `--id` is an idempotency key: a retry
  with the same key posts once. `--title` adds a title.
- `--format json` prints JSON for `list`, `show` and `members`.

## Change a room

```bash
usvc seller rooms set <room> --description "Status updates for this service."
usvc seller rooms set <room> --status readonly
usvc seller rooms set <room> --retention 86400
```

`set` changes `--name`, `--description` (Markdown; `''` clears it),
`--retention` (seconds to keep messages; `0` keeps none) and `--status`
(`readonly`: only the owner and moderators post; `active` undoes it). Your role
in the room decides what you may change; the platform refuses the rest. A
`helpdesk` room keeps every message, and its retention cannot be changed.

## Invite and join

```bash
usvc seller rooms invite <room> --role member --max-uses 10 --expires-in-days 3
usvc seller rooms invitations <room>
usvc seller rooms revoke <room> <code-id>
usvc seller rooms join <code>
usvc seller rooms leave <room>
```

`--role` is `readonly`, `member` (the default) or `moderator`; a code expires
after 7 days unless you pass `--expires-in-days`. `invitations --all` also lists
used, expired and revoked codes. The owner of a room cannot leave it.

## Choose how a room reaches you

A connector is a named set of services the room uses for you: a notify service,
an email service and a post service, each given by its service path.

```bash
usvc seller rooms delivery helpdesk
usvc seller rooms connector-add helpdesk alerts --notify <notify-service-path>
usvc seller rooms connector-set helpdesk alerts --email off
usvc seller rooms connector-set helpdesk alerts --default
usvc seller rooms connector-rm helpdesk alerts
```

`delivery` prints your connectors for the room as JSON. `off` turns one service
of a connector off.

## Chat from the terminal

`usvc seller rooms chat` opens a room, shows new messages as they arrive and
posts what you type. It needs the `chat` extra:

```bash
pip install "unitysvc-sellers[chat]"
usvc seller rooms chat                        # the most recently active room
usvc seller rooms chat @helpdesk              # by id, @handle or name prefix
usvc seller rooms chat --enrollment <id>      # an enrollment's room
usvc seller rooms chat --join <code>          # redeem a code, then open its room
```

The key needs read and write access to rooms (`api:rooms`). Use a key of your
own on the seller account, so your replies carry your name. Type `/help` in the
chat for its commands.
