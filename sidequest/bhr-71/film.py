"""Render review frames using the same canvas code and camera path as the page."""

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


def render_frames(spec, page, pipe):
    # Sample the same native-pixel camera path as drawStory. Use area-filtered
    # levels for large reductions so stars remain stable on a moving frame.
    import cv2, numpy as np

    cv2.setNumThreads(5)
    width, height = 2160, 1856

    def smooth(t):
        t = max(0, min(1, t))
        return t * t * (3 - 2 * t)

    def read_hud(t):
        buf = base64.b64decode(page.evaluate("t=>hud(t)", t))
        return cv2.imdecode(np.frombuffer(buf, np.uint8), 1)

    cards = [read_hud(beat[0]) for beat in spec["beats"]]
    optical = cv2.resize(
        cv2.imread(str(proof / "void.png")),
        (width, height),
        interpolation=cv2.INTER_AREA,
    )
    src = cv2.imread(str(master))
    base = cv2.resize(src, (width, height), interpolation=cv2.INTER_AREA)
    levels = [src, cv2.pyrDown(src)]
    levels.append(cv2.pyrDown(levels[-1]))
    for n in range(30 * spec["duration"]):
        t = n / 30
        a, b = next(
            (a, b)
            for a, b in zip(spec["poses"], spec["poses"][1:])
            if a[0] <= t <= b[0]
        )
        f = smooth((t - a[0]) / (b[0] - a[0]))
        x, y = [a[k] + f * (b[k] - a[k]) for k in [1, 2]]
        z = a[3] * (b[3] / a[3]) ** f
        mix = min(1, t / spec["beats"][1][0], (spec["duration"] - t) / spec["loop"])
        if z == 1:
            frame = cv2.addWeighted(optical, 1 - mix, base, mix, 0)
        else:

            def sample(i):
                scale = 2**i
                sx, sy = 11176 / (z * width * scale), 9608 / (z * height * scale)
                matrix = np.array(
                    [
                        [sx, 0, x / scale - 0.5 - sx * (width - 1) / 2],
                        [0, sy, y / scale - 0.5 - sy * (height - 1) / 2],
                    ]
                )
                return cv2.warpAffine(
                    levels[i],
                    matrix,
                    (width, height),
                    flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                    borderMode=cv2.BORDER_REPLICATE,
                )

            level = np.clip(np.log2(11176 / (width * z)) - 0.5, 0, 2)
            i = int(level)
            frame = sample(i)
            if level > i:
                frame = cv2.addWeighted(
                    frame, 1 - (level - i), sample(i + 1), level - i, 0
                )
            if z < 1.2:
                # Use the same crop at level 2 near the full-frame endpoint.
                if z < 1.002:
                    frame = cv2.addWeighted(
                        base,
                        1 - smooth((z - 1) / 0.002),
                        frame,
                        smooth((z - 1) / 0.002),
                        0,
                    )
        for start, end, cx, cy, r in spec["rings"]:
            if not start < t < end:
                continue
            opacity = smooth((t - start) / 0.38) * smooth((end - t) / 0.3)
            center = (
                round((width / 2 + (cx - x) * width * z / 11176) * 16),
                round((height / 2 + (cy - y) * width * z / 11176) * 16),
            )
            radius = round(r * width * z / 11176 * 16)
            overlay = frame.copy()
            cv2.circle(overlay, center, radius, (0, 0, 0), 11, cv2.LINE_AA, 4)
            cv2.addWeighted(
                overlay, 0.68 * opacity, frame, 1 - 0.68 * opacity, 0, dst=frame
            )
            overlay[:] = frame
            cv2.circle(overlay, center, radius, (166, 227, 255), 5, cv2.LINE_AA, 4)
            cv2.addWeighted(overlay, opacity, frame, 1 - opacity, 0, dst=frame)
        idx = max(i for i, k in enumerate(spec["beats"]) if k[0] <= t)
        if t > spec["duration"] - spec["loop"] / 2:
            idx = 0
        frame[:368, :1615] = cards[idx][:368, :1615]
        pipe.write(frame.tobytes())
        if n % 30 == 0:
            print(n, flush=True)


def make_gif(mp4):
    # Every fifth frame pair spans the same timeline. Two GIF intervals span the wrap.
    vf = "fps=12:start_time=0:round=up,scale=512:-2:flags=lanczos"
    palette = Path("cache/palette.png")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(mp4),
            "-vf",
            vf + ",palettegen=max_colors=160:reserve_transparent=1",
            "-frames:v",
            "1",
            str(palette),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(mp4),
            "-i",
            str(palette),
            "-lavfi",
            f"[0:v]{vf}[a];[a][1:v]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
            "-loop",
            "0",
            str(web / "bhr71-story.gif"),
        ],
        check=True,
    )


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
            window.hud=t=>{
              const tile=document.createElement("canvas");tile.width=1616;tile.height=369;
              const empty=document.createElement("canvas");empty.width=empty.height=1;
              drawStory(canvas,spec,empty,empty,t);
              tile.getContext("2d").drawImage(canvas,0,0);
              return tile.toDataURL().split(",")[1];
            };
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
        if "--export" in sys.argv:

            mp4 = web / "bhr71_wavelengths.mp4"
            server.encoder = subprocess.Popen(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "bgr24",
                    "-s",
                    "2160x1856",
                    "-framerate",
                    "30",
                    "-i",
                    "-",
                    "-vf",
                    "scale=out_color_matrix=bt709,format=yuv420p",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "6",
                    "-preset",
                    "fast",
                    "-crf",
                    "16",
                    "-colorspace",
                    "bt709",
                    "-color_trc",
                    "bt709",
                    "-color_primaries",
                    "bt709",
                    "-movflags",
                    "+faststart",
                    "-an",
                    str(mp4),
                ],
                stdin=subprocess.PIPE,
            )
            try:
                render_frames(spec, page, server.encoder.stdin)
            finally:
                server.encoder.stdin.close()
                if server.encoder.wait():
                    raise RuntimeError("Video encoder failed")
            make_gif(mp4)
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    main()
