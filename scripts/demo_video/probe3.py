import asyncio, sys, httpx
from cdp import Chrome
OUT = sys.argv[1]
async def main():
    tok = httpx.post("http://localhost:8765/api/auth/login", json={"username": "demo_umar", "password": "DemoVideo#2026"}).json()["token"]
    c = Chrome(); await c.start()
    await c.goto("http://localhost:8765/", 2)
    await c.js(f"localStorage.setItem('secondmind.token','{tok}')")
    await c.goto("http://localhost:8765/", 3)
    await c.click_text("Openings", "nav button")
    await asyncio.sleep(1.5)
    await c.click("input[aria-label='Search openings']")
    await c.type("caro")
    await asyncio.sleep(1)
    await c.shot(f"{OUT}/q_search.png")
    await c.click(".op-card")
    await asyncio.sleep(2.5)
    await c.shot(f"{OUT}/q_course.png")
    print(await c.js("[...document.querySelectorAll('button')].filter(b=>b.offsetParent).map(b=>b.textContent.trim()).join(' | ')"))
    print(await c.js("document.querySelector('.coach-bubble')?.innerText"))
    await c.close()
asyncio.run(main())
