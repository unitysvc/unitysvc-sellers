# Promotions and groups

A **promotion** changes what customers pay for some of your services, for
example 20% off for a launch month. A **service group** collects your services
by a rule, so a promotion can name the group instead of each service. How they
work on the platform:
[promotion](https://unitysvc.com/docs?audience=seller&topic=promotion) and
[service group](https://unitysvc.com/docs?audience=seller&topic=service-group).

Both are files in your repository, uploaded with their own commands and matched
by `name`: uploading a file whose name exists updates that promotion or group.
Every field: [groups and promotions](../reference/service-group.md).

## Write the files

```text
my-services/
├── specs/
├── groups/
│   └── my-llm-services.json
└── promotions/
    └── launch-week.json
```

Each file is JSON or TOML, directly in `groups/` or `promotions/` (subfolders are
not read).

`groups/my-llm-services.json`:

```json
{
  "name": "my-llm-services",
  "display_name": "My LLM services",
  "membership_rules": { "expression": "service_type == 'llm'" }
}
```

`promotions/launch-week.json`:

```json
{
  "name": "launch-week",
  "description": "20% off my LLM services",
  "scope": { "service_groups": ["my-llm-services"] },
  "pricing": { "type": "expr", "expr": "customer_charge * 0.80" },
  "status": "active"
}
```

## Check them

`specs validate` does not read `groups/` or `promotions/`, and the upload
commands send the files as they are. To check them against their schemas on your
machine, run this from the repository root:

```bash
python -c '
from pathlib import Path
from unitysvc_core.utils import load_data_file
from unitysvc_core.models.promotion_data import PromotionV1
from unitysvc_core.models.service_group_data import ServiceGroupV1
for folder, model in (("promotions", PromotionV1), ("groups", ServiceGroupV1)):
    for f in sorted(Path(folder).glob("*.json")) + sorted(Path(folder).glob("*.toml")):
        model.model_validate(load_data_file(f)[0])
        print("ok", f)
'
```

It uses the Python environment `unitysvc-sellers` is installed in. It reports
misspelled fields and values outside their choices. The platform checks the
rest on upload, such as whether it accepts the `pricing`.

## Upload

Run from the repository root, groups first, since a promotion can name them:

```bash
usvc seller groups upload
usvc seller promotions upload
```

Each command sends every file in its folder and reports each one as upserted or
failed. There is no dry run.

- **A group is created `private`**, whatever its `status`. A new group with no
  `parent_group_name` goes under your root group. It holds only your own
  services. Uploading it again changes its `display_name`, `description`,
  `membership_rules` and `sort_order`.
- **A promotion takes the `status` in its file at every upload**, `draft` when
  the file has none. Only an `active` promotion changes prices. If you activate
  or pause it with a command, set the same `status` in the file, or the next
  upload changes it back.
- Developer sellers cannot upload promotions.

## Manage them

```bash
usvc seller groups list
usvc seller groups show my-llm-services
usvc seller groups delete my-llm-services

usvc seller promotions list
usvc seller promotions show launch-week
usvc seller promotions activate launch-week
usvc seller promotions pause launch-week
usvc seller promotions delete launch-week
```

Only `draft` and `private` groups can be deleted, and your root group cannot.
Deleting a file from the repository does not delete the group or promotion;
delete it with the command.
