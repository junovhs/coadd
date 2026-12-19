import requests, concurrent.futures as cf
from astropy.io import fits

from pathlib import Path

base = "https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:{}/product/"


files = [
    "jw05408-o020_t020_nircam_" + b + "_i2d.fits"
    for b in ("f150w2-f162m", "f150w2-f164n", "clear-f444w", "f444w-f470n")
] + [
    b + "_drc.fits"
    for b in "j9dk07010 j9dk07020 j9dk27010 jcn008010 jcn008020 jcn0a8010".split()
]


def download(f):
    url = base.format("JWST" if f.startswith("jw") else "HST") + f
    path = Path("out/cache") / f
    if path.exists():
        return
    tmp = path.with_suffix(".partial")
    size = int(
        requests.get(url, headers={"Range": "bytes=0-1"}, stream=True, timeout=90)
        .headers["Content-Range"]
        .split("/")[-1]
    )
    with tmp.open("ab") as out:
        out.truncate(size)

    def chunk(start):
        end = min(start + 33554432, size) - 1
        flag = Path(str(tmp) + str(start))
        if flag.exists():
            return
        for attempt in range(5):
            try:
                r = requests.get(
                    url,
                    headers={"Range": f"bytes={start}-{end}"},
                    timeout=120,
                )
                r.raise_for_status()
                assert r.headers["Content-Range"] == f"bytes {start}-{end}/{size}"
                assert len(r.content) == end - start + 1
                with tmp.open("r+b") as out:
                    out.seek(start)
                    out.write(r.content)

                flag.touch()
                return
            except Exception as exc:
                print(f, exc, flush=True)
                if attempt == 4:
                    raise

    starts = list(range(0, size, 33554432))
    with cf.ThreadPoolExecutor(5) as pool:
        list(pool.map(chunk, starts))
    with fits.open(tmp) as h:
        h.verify("exception")
        assert h["SCI"].shape == h["WHT"].shape
        assert h["SCI"].header["BITPIX"] == -32
    tmp.rename(path)
    for start in starts:
        Path(str(tmp) + str(start)).unlink()
    print(f, "ready", flush=True)


if __name__ == "__main__":
    Path("out/cache").mkdir(exist_ok=True)
    with cf.ThreadPoolExecutor(5) as pool:
        list(pool.map(download, files))
