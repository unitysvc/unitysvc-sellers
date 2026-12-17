"""Act for each customer enrolled in a service: read their profile, notify them."""

from unitysvc import Client as CustomerClient

from unitysvc_sellers import Client, SellerSDKError

SERVICE_NAME = "acme/digest"


def main(client: Client) -> None:
    for svc in client.services.iter_all(name=SERVICE_NAME):
        if svc.name != SERVICE_NAME:
            continue
        for enrollment in client.enrollments.iter_all(service_id=svc.id, status="active"):
            try:
                # The key is released when the block ends, also on an error.
                with client.enrollments.lease_key(enrollment.id) as credential:
                    with CustomerClient(api_key=credential.apikey) as customer:
                        response = customer.dispatch("me/profile", method="GET")
                        response.raise_for_status()
                        profile = response.json()["profile"]
                        message = {"title": "Result", "body": f"Read {len(profile)} profile fields"}
                        customer.dispatch("notify", json=message).raise_for_status()
            except SellerSDKError as error:  # one failure does not stop the scan
                print(enrollment.id, error)


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
