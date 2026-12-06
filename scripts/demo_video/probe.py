import asyncio, sys
from cdp import Chrome
async def main():
    c = Chrome()
    await c.start()
    await c.goto("http://localhost:8765/", 3)
    await c.shot(sys.argv[1] + "/s_landing.png")
    print(await c.js("document.body.innerText.slice(0,400)"))
    await c.close()
asyncio.run(main())
