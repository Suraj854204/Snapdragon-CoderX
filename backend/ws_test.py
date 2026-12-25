import asyncio
import websockets

import auth

async def main():
    async with websockets.connect(f"ws://localhost:8765?token={auth.get_token()}") as ws:
        print("CONNECTED to CoderX WebSocket")
        try:
            message = await asyncio.wait_for(ws.recv(), timeout=5)
            print("MESSAGE:", message)
        except asyncio.TimeoutError:
            print("CONNECTED, but no message received yet.")

asyncio.run(main())