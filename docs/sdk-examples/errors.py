"""Catch SDK errors."""

import httpx

from unitysvc_sellers import APIError, AuthenticationError, Client, NotFoundError, SellerSDKError


def main(client: Client) -> None:
    try:
        client.services.get("00000000-0000-0000-0000-000000000000")
    except NotFoundError:
        print("no such service")
    except AuthenticationError:
        raise SystemExit("check UNITYSVC_SELLER_API_KEY")
    except APIError as error:  # any other error status
        print(error.status_code, error.detail)
    except SellerSDKError as error:
        print(error)
    except httpx.HTTPError as error:  # no reply: DNS, connection, timeout
        raise SystemExit(f"could not reach the API: {error}")


if __name__ == "__main__":
    with Client.from_env() as client:
        main(client)
