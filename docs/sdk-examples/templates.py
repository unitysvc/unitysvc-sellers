"""Create a draft service from a platform template."""

from unitysvc_sellers import Client

TEMPLATE_NAME = "TEMPLATE_NAME"  # one of the names this script prints
PARAMETERS: dict[str, object] = {}  # as the template's parameter_schema asks
SERVICE_NAME = "acme/from-template"


def main(client: Client) -> None:
    templates = client.templates.list().data
    for template in templates:
        print(template.name, template.version, template.parameter_schema.to_dict())

    matches = [t for t in templates if t.name == TEMPLATE_NAME]
    if not matches:
        raise SystemExit("set TEMPLATE_NAME and PARAMETERS, then run again")
    template_id = matches[0].id  # the methods below take the id, not the name

    # Preview: nothing is created.
    print(client.services.render_from_template(template_id, parameters=PARAMETERS))

    queued = client.services.create_from_template(
        template_id,
        parameters=PARAMETERS,
        name=SERVICE_NAME,
        # auto_submit=True would also submit the draft for review.
    )
    task_id = str(queued.task_id)
    task = client.tasks.wait(task_id, timeout=300)[task_id]
    if task["status"] != "completed":
        raise SystemExit(f"failed: {task.get('error') or task.get('message')}")
    print("service_id:", task["result"]["service_id"])


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
