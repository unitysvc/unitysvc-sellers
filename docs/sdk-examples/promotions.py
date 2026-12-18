"""Create a promotion as a draft, change it, and delete it.

A draft changes no price. Setting ``status`` to ``active`` does.
"""

from unitysvc_sellers import Client

CODE = "SDK-EXAMPLE"  # choose your own: customers redeem this code


def main(client: Client) -> None:
    # Creates the promotion, or updates the one with this name.
    promotion = client.promotions.upsert(
        {
            "name": "sdk-example-promotion",
            "scope": {"customers": {"code": CODE}},
            "pricing": {"type": "expr", "expr": "customer_charge * 0.80"},  # 20% off
            "status": "draft",
        }
    )
    print(promotion.id, promotion.code, promotion.status)

    for other in client.promotions.iter_all(status="draft"):
        print(other.name, other.code, other.status)

    promotion.update({"priority": 10})
    promotion = promotion.refresh()
    print(promotion.priority)

    promotion.delete()  # permanent


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
