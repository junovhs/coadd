"""Render BHR 71 directly to a looping GIF and phone-size review frames."""

from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import base64, json, subprocess, sys
from playwright.sync_api import sync_playwright
from PIL import Image
from plates import web, proof, master


class Local(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def translate_path(self, path):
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
        self.wfile.write(b'<canvas width="1200" height="1792"></canvas>')


def make_gif(spec, page):
    # Feed lossless frames directly to the GIF palette and encoder.
    frames = Path("cache/portrait-frames")
    frames.mkdir(parents=True, exist_ok=True)
    fps = 20
    count = spec["duration"] * fps
    for n in range(count):
        data = page.evaluate("t=>frame(t)", n / fps)
        (frames / f"{n:04d}.png").write_bytes(base64.b64decode(data))
        if n % fps == 0:
            print(n, flush=True)
    inputs = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-framerate",
        str(fps),
        "-i",
        str(frames / "%04d.png"),
    ]
    vf = f"trim=end_frame={count},scale=600:896:flags=lanczos"
    palette = frames / "palette.png"
    output = frames / "bhr71-story.gif"
    subprocess.run(
        inputs
        + ["-vf", vf + ",palettegen=max_colors=256", "-frames:v", "1", str(palette)],
        check=True,
    )
    subprocess.run(
        inputs
        + [
            "-i",
            str(palette),
            "-lavfi",
            f"[0:v]{vf}[a];[a][1:v]paletteuse=dither=bayer:bayer_scale=2:diff_mode=rectangle",
            "-loop",
            "0",
            str(output),
        ],
        check=True,
    )

    # Gifsicle 1.96 optimizes the moving star field after palette mapping.
    packed = frames / "packed.gif"
    subprocess.run(
        ["gifsicle", "--lossy=72", str(output), "-o", str(packed)], check=True
    )
    packed.replace(output)
    if output.stat().st_size >= 20_000_000:
        raise ValueError("GIF must be under 20 MB")
    with Image.open(output) as gif:
        if gif.n_frames != count or gif.info.get("loop") != 0:
            raise ValueError("Expected all frames in an infinite loop")
        for n in range(count):
            gif.seek(n)
            if gif.info.get("duration") != 1000 // fps:
                raise ValueError(f"Unexpected duration for frame {n}")
    output.replace(web / output.name)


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
            const [a,b]=await Promise.all(['/gri-2794.webp','/master.png'].map(async url=>{
              let img=new Image();img.src=url;await img.decode();return img;
            }));
            const canvas=document.querySelector('canvas');
            window.frame=t=>{drawStory(canvas,spec,a,b,t);return canvas.toDataURL().split(',')[1];};
        }""",
            spec,
        )
        sheet = Image.new("RGB", (430 * 3 + 16, 642), "#22242a")
        for i, t in enumerate(spec["stills"]):
            p = proof / (["tunnel", "twins", "impact"][i] + ".png")
            p.write_bytes(base64.b64decode(page.evaluate("t=>frame(t)", t)))
            sheet.paste(
                Image.open(p)
                .convert("RGB")
                .resize((430, 642), Image.Resampling.LANCZOS),
                (438 * i, 0),
            )
        sheet.save(proof / "callouts.png")
        if "--export" in sys.argv:

            make_gif(spec, page)
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    main()
