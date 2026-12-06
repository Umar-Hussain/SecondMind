import asyncio, sys, httpx
from cdp import Chrome
OUT = sys.argv[1]
async def main():
    tok = httpx.post("http://localhost:8765/api/auth/login", json={"username": "demo_umar", "password": "DemoVideo#2026"}).json()["token"]
    c = Chrome(); await c.start()
    await c.goto("http://localhost:8765/", 2)
    await c.js(f"localStorage.setItem('secondmind.token','{tok}')")
    await c.goto("http://localhost:8765/", 3)
    print(await c.js("[...document.querySelectorAll('nav button, nav a')].map(b=>b.textContent.trim()).join(' | ')"))
    for name in ["Openings", "Game Check", "Weak Spots", "Drills", "Progress", "Scout"]:
        await c.click_text(name, "nav button, nav a, button")
        await asyncio.sleep(2.5)
        await c.shot(f"{OUT}/p_{name.replace(' ','_')}.png")
        print(name, (await c.js("document.body.innerText.slice(0,200)")).replace("\n"," / "))
    await c.close()
asyncio.run(main())
