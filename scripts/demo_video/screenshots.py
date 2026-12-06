"""Screenshots of the demo account for the slides: python screenshots.py <out_dir>"""
import asyncio, sys, httpx
from cdp import Chrome
OUT = sys.argv[1]
async def main():
    tok = httpx.post("http://localhost:8765/api/auth/login", json={"username": "demo_umar", "password": "DemoVideo#2026"}).json()["token"]
    c = Chrome(port=9444, width=1366, height=768); await c.start()
    await c.goto("http://localhost:8765/", 2)
    await c.js(f"localStorage.setItem('secondmind.token','{tok}')")
    await c.goto("http://localhost:8765/", 3)
    await c.click_text("Openings", "nav button"); await asyncio.sleep(1.5)
    await c.js("document.querySelector('.op-card')?.scrollIntoView(); window.scrollTo(0, 330)"); await asyncio.sleep(1)
    await c.shot(f"{OUT}/openings.png")
    await c.click_text("Advance Variation", "h3"); await asyncio.sleep(2.5)
    await c.click_text("Learn", "button.mode-btn,button"); await asyncio.sleep(2)
    for a, b in (("e2", "e4"), ("d2", "d4")):
        await c.move(a, b); await asyncio.sleep(3)
    await c.shot(f"{OUT}/trainer.png")
    await c.click_text("Game Check", "nav button"); await asyncio.sleep(2.5)
    await c.js("window.scrollTo(0, 330)"); await asyncio.sleep(1)
    await c.shot(f"{OUT}/gamecheck.png")
    await c.click_text("Weak Spots", "nav button"); await asyncio.sleep(2.5)
    await c.click(".rp-card"); await asyncio.sleep(2.5)
    await c.move("f3", "e5"); await asyncio.sleep(1.2)
    await c.move("b5", "a4"); await asyncio.sleep(2.5)
    await c.shot(f"{OUT}/weakspot.png")
    await c.click_text("Progress", "nav button"); await asyncio.sleep(2.5)
    await c.shot(f"{OUT}/progress.png")
    await c.close()
asyncio.run(main())
