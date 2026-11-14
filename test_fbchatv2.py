
import asyncio
import json
from pathlib import Path

from fbchat_v2._core._session import dataGetHome


async def main():
    # Load existing Messenger cookies
    cookie_file = Path("cookies/session.json")

    with open(cookie_file, "r", encoding="utf-8") as file:
        cookies = json.load(file)

    # Convert cookies to a format expected by fbchat-v2
    cookie_string = "; ".join(
        f"{cookie['name']}={cookie['value']}"
        for cookie in cookies
    )

    # Try logging in
    print("[TEST] Connecting to Facebook...")

    session = await dataGetHome(cookie_string)

    if session is None:
        print("[TEST] Login failed!")
        return

    print("[TEST] Login successful!")
    print("[TEST] Account ID recognized:", bool(session.get("FacebookID")))


asyncio.run(main())
