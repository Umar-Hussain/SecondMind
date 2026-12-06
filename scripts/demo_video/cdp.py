"""Tiny Chrome DevTools driver: launch Chrome, run JavaScript, click and type like a person, capture frames."""

from __future__ import annotations

import asyncio
import base64
import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


class Chrome:
    def __init__(self, port: int = 9333, width: int = 1366, height: int = 768):
        self.port, self.w, self.h = port, width, height
        self.proc = None
        self.ws = None
        self._id = 0
        self._pending: dict[int, asyncio.Future] = {}
        self.frames: list[tuple[float, bytes]] = []
        self._listener = None

    async def start(self) -> None:
        profile = tempfile.mkdtemp(prefix="smvideo-")
        self.proc = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={self.port}",
                                      f"--window-size={self.w},{self.h}", f"--user-data-dir={profile}",
                                      "--hide-scrollbars", "--force-device-scale-factor=1", "--mute-audio",
                                      "--no-first-run", "--disable-gpu", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json"))
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:
                await asyncio.sleep(0.5)
        self.ws = await websockets.connect(page["webSocketDebuggerUrl"], max_size=None)
        self._listener = asyncio.create_task(self._listen())
        await self.send("Page.enable")
        await self.send("Emulation.setDeviceMetricsOverride", width=self.w, height=self.h, deviceScaleFactor=1, mobile=False)

    async def _listen(self) -> None:
        async for raw in self.ws:
            msg = json.loads(raw)
            if "id" in msg and msg["id"] in self._pending:
                self._pending.pop(msg["id"]).set_result(msg)
            elif msg.get("method") == "Page.screencastFrame":
                self.frames.append((time.perf_counter(), base64.b64decode(msg["params"]["data"])))
                asyncio.create_task(self.send("Page.screencastFrameAck", sessionId=msg["params"]["sessionId"]))

    async def send(self, method: str, **params):
        self._id += 1
        fut = asyncio.get_running_loop().create_future()
        self._pending[self._id] = fut
        await self.ws.send(json.dumps({"id": self._id, "method": method, "params": params}))
        msg = await fut
        if "error" in msg:
            raise RuntimeError(f"{method}: {msg['error']}")
        return msg.get("result", {})

    async def js(self, expr: str):
        r = await self.send("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", "js error"))
        return r["result"].get("value")

    async def goto(self, url: str, wait: float = 1.5) -> None:
        await self.send("Page.navigate", url=url)
        await asyncio.sleep(wait)

    async def shot(self, path: str) -> None:
        r = await self.send("Page.captureScreenshot", format="png")
        Path(path).write_bytes(base64.b64decode(r["data"]))

    async def mouse(self, x: float, y: float, kind: str = "mouseMoved", **kw) -> None:
        await self.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, **kw)

    async def click_xy(self, x: float, y: float) -> None:
        await self.glide(x, y)
        await self.mouse(x, y, "mousePressed", button="left", clickCount=1)
        await self.mouse(x, y, "mouseReleased", button="left", clickCount=1)

    async def glide(self, x: float, y: float, steps: int = 14) -> None:
        sx, sy = getattr(self, "_mx", self.w / 2), getattr(self, "_my", self.h / 2)
        for i in range(1, steps + 1):
            t = i / steps
            t = t * t * (3 - 2 * t)  # ease in-out
            await self.mouse(sx + (x - sx) * t, sy + (y - sy) * t)
            await asyncio.sleep(0.016)
        self._mx, self._my = x, y

    async def center(self, selector: str):
        return await self.js(f"""(()=>{{const e=document.querySelector({json.dumps(selector)});if(!e)return null;
          let r=e.getBoundingClientRect();if(r.top<70||r.bottom>innerHeight-20){{e.scrollIntoView({{block:'center',behavior:'instant'}});r=e.getBoundingClientRect();}}
          return [r.x+r.width/2,r.y+r.height/2];}})()""")

    async def click(self, selector: str) -> None:
        c = await self.center(selector)
        if not c:
            raise RuntimeError(f"not found: {selector}")
        await self.click_xy(*c)

    async def center_text(self, text: str, tags: str = "button,a,[role=button],li,h3"):
        return await self.js(f"""(()=>{{const t={json.dumps(text)}.toLowerCase();
          const e=[...document.querySelectorAll({json.dumps(tags)})].find(x=>x.offsetParent&&x.textContent.trim().toLowerCase().startsWith(t));
          if(!e)return null;let r=e.getBoundingClientRect();if(r.top<70||r.bottom>innerHeight-20){{e.scrollIntoView({{block:'center',behavior:'instant'}});r=e.getBoundingClientRect();}}
          return [r.x+r.width/2,r.y+r.height/2];}})()""")

    async def click_text(self, text: str, tags: str = "button,a,[role=button],li,h3", wait: float = 12.0) -> None:
        c = None
        for _ in range(int(wait / 0.5) + 1):
            c = await self.center_text(text, tags)
            if c:
                break
            await asyncio.sleep(0.5)
        if not c:
            raise RuntimeError(f"text not found: {text}")
        await self.click_xy(*c)

    async def type(self, text: str, delay: float = 0.045) -> None:
        for ch in text:
            await self.send("Input.insertText", text=ch)
            await asyncio.sleep(delay)

    async def square_xy(self, sq: str):
        return await self.js(f"""(()=>{{const e=document.querySelector('[data-square="{sq}"]');if(!e)return null;
          const r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];}})()""")

    async def move(self, frm: str, to: str) -> None:
        a, b = await self.square_xy(frm), await self.square_xy(to)
        await self.click_xy(*a)
        await asyncio.sleep(0.35)
        await self.click_xy(*b)

    async def start_capture(self, quality: int = 80) -> None:
        self.frames.clear()
        await self.send("Page.startScreencast", format="jpeg", quality=quality, maxWidth=self.w, maxHeight=self.h, everyNthFrame=1)

    async def stop_capture(self) -> None:
        await self.send("Page.stopScreencast")

    async def close(self) -> None:
        try:
            await self.send("Browser.close")
        except Exception:
            pass
        if self.proc:
            self.proc.terminate()
