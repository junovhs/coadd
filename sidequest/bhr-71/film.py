"""Render review frames using the same canvas code and camera path as the page."""

from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import base64, json
from playwright.sync_api import sync_playwright
from PIL import Image
from plates import web, proof, master


class Local(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def translate_path(self, path):
        if path == "/void.png":
            return str(proof / "void.png")
        if path == "/master.png":
            return str(master)
        if path == "/player.js":
            return str(web.parent.parent / "bhr-71.js")
        return str(web / Path(path).name)

    def do_GET(self):
        if self.path != "/":
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b'<canvas width="2160" height="1856"></canvas>')


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Local)
    Thread(target=server.serve_forever, daemon=True).start()
    spec = json.loads((web / "story.json").read_text(encoding="utf8"))
    (proof / "reddit-title.txt").write_text(spec["redditTitle"], encoding="utf8")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-gpu"])
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}")
        page.evaluate(
            """async spec=>{
            const {drawStory}=await import('/player.js');
            const [a,b]=await Promise.all(['/void.png','/master.png'].map(async url=>{
              let img=new Image();img.src=url;await img.decode();return img;
            }));
            const canvas=document.querySelector('canvas');
            window.frame=t=>{drawStory(canvas,spec,a,b,t);return canvas.toDataURL().split(',')[1];};
        }""",
            spec,
        )
        sheet = Image.new("RGB", (393 * 3 + 16, 338), "#22242a")
        for i, t in enumerate(spec["stills"]):
            p = proof / (["tunnel", "twins", "impact"][i] + ".png")
            p.write_bytes(base64.b64decode(page.evaluate("t=>frame(t)", t)))
            sheet.paste(
                Image.open(p)
                .convert("RGB")
                .resize((393, 338), Image.Resampling.LANCZOS),
                (401 * i, 0),
            )
        sheet.save(proof / "callouts.png")
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    main()
