"""用无头 Edge/Chrome（DevTools 协议）自动截取界面截图，供文档使用。

前提：服务已在 --base 指定的地址运行，且数据库已用 seed_demo.py 生成演示数据。
用法：python scripts/screenshots.py --base http://127.0.0.1:5000 --out docs/screenshots
"""
import argparse
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import requests
import websocket

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium",
]


class Page:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=30)
        self.next_id = 0

    def send(self, method, **params):
        self.next_id += 1
        self.ws.send(json.dumps({"id": self.next_id, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.next_id:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})

    def js(self, expr, wait=0.6):
        r = self.send("Runtime.evaluate", expression=f"(async () => {{ {expr} }})()", awaitPromise=True, returnByValue=True)
        time.sleep(wait)
        return r.get("result", {}).get("value")

    def shot(self, path):
        forced = self.js("return matchMedia('(forced-colors: active)').matches;", 0)
        if forced:
            print("警告：截图时处于强制颜色模式", path)
        data = self.send("Page.captureScreenshot", format="png")["data"]
        Path(path).write_bytes(base64.b64decode(data))
        print("已保存", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:5000")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "docs" / "screenshots"))
    ap.add_argument("--password", default="demo" + "1234")
    ap.add_argument("--port", type=int, default=9333)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    exe = next((b for b in BROWSERS if os.path.exists(b)), None) or shutil.which("msedge") or shutil.which("chrome")
    profile = tempfile.mkdtemp(prefix="sb_shot_")
    proc = subprocess.Popen([exe, "--headless=new", f"--remote-debugging-port={args.port}", f"--user-data-dir={profile}",
                             "--no-first-run", "--hide-scrollbars", "--lang=zh-CN", "about:blank"])
    try:
        for _ in range(50):
            try:
                pages = requests.get(f"http://127.0.0.1:{args.port}/json/list", timeout=1).json()
                target = next(p for p in pages if p["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        page = Page(target["webSocketDebuggerUrl"])
        page.send("Page.enable")
        page.send("Emulation.setDeviceMetricsOverride", width=1440, height=860, deviceScaleFactor=1.5, mobile=False)
        # 固定配色环境：浅色、无强制颜色（Windows 高对比度主题会让无头浏览器进入 forced-colors 模式）
        page.send("Emulation.setEmulatedMedia", features=[
            {"name": "prefers-color-scheme", "value": "light"},
            {"name": "forced-colors", "value": "none"},
            {"name": "prefers-contrast", "value": "no-preference"},
        ])
        try:
            page.send("Emulation.setAutoDarkModeOverride", enabled=False)  # 防止浏览器自动反色
        except RuntimeError:
            pass
        page.send("Page.navigate", url=args.base + "/")
        time.sleep(1.5)
        page.js("localStorage.clear(); location.reload();", 1.5)
        page.js("document.querySelector('#login-form [name=account]').value = 'demo';", 0.2)
        page.shot(out / "01_login.png")

        token = page.js(f"""
            const r = await fetch('/api/auth/login', {{method: 'POST', headers: {{'Content-Type': 'application/json'}},
              body: JSON.stringify({{account: 'demo', password: {json.dumps(args.password)}}})}});
            const j = await r.json(); localStorage.setItem('sb_token', j.data.token);
            const ps = await (await fetch('/api/projects', {{headers: {{Authorization: 'Bearer ' + j.data.token}}}})).json();
            localStorage.setItem('sb_project', ps.data.find(p => p.code === 'BOOK').id);
            setTimeout(() => location.reload(), 50); return j.data.token;""", 2.0)
        assert token, "登录失败，请检查演示数据和密码"

        def tab(name):
            page.js(f"document.querySelector('[data-tab={name}]').click();", 1.0)

        def project(code):
            page.js(f"[...document.querySelectorAll('#project-list li')].find(li => li.textContent.includes('{code}')).click();", 1.2)

        tab("board")
        page.shot(out / "02_board.png")
        tab("sprints")
        page.shot(out / "06_sprints_burndown.png")
        page.js("document.querySelectorAll('.sprint-card')[1].click();", 1.0)
        page.shot(out / "06b_sprint_closed_burndown.png")
        tab("stats")
        page.shot(out / "07_stats.png")
        tab("members")
        page.shot(out / "08_members.png")

        project("SB")
        tab("backlog")
        page.shot(out / "03_backlog.png")
        page.js("document.querySelector('#backlog-new').click();", 0.8)
        page.js("""const f = document.querySelector('#story-form');
            f.title.value = '按课程模板导出用户故事文档'; f.role_as.value = '参加软件工程课程的学生';
            f.want.value = '把项目中的用户故事一键导出为课程要求格式的 Word 文档';
            f.so_that.value = '减少手工整理敏捷报告的时间';
            f.acceptance.value = '导出文档包含封面信息和修改记录\\n每个故事包含基本信息表格\\n每个故事包含编号的验收条件';
            f.priority.value = 'High'; f.points.value = '5'; f.category.value = '文档';""", 0.4)
        page.shot(out / "04_story_form.png")
        page.js("document.querySelector('[data-close]').click();", 0.4)
        page.js("document.querySelector('tr.clickable').click();", 1.0)
        page.shot(out / "05_story_detail.png")
        page.js("document.querySelector('[data-close]').click();", 0.4)

        # 看板上把已关闭迭代中的故事拖到“进行中”列（合成 drop 事件，走真实的拖放处理函数），触发业务规则提示
        tab("board")
        page.js("""const card = document.querySelector('.card');
            const dt = new DataTransfer(); dt.setData('text/plain', card.dataset.id);
            const col = document.querySelector('.column[data-status=doing]');
            col.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true}));""", 0.8)
        page.shot(out / "09_rule_violation.png")
    finally:
        proc.terminate()
        try:
            proc.wait(5)
        except Exception:
            proc.kill()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()
