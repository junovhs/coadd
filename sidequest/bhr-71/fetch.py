import requests, concurrent.futures as cf
from astropy.io import fits

from pathlib import Path

base = "https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:JWST/product/"
files = [
    "jw05552-o006_t006_nircam_clear-f" + b + "_i2d.fits"
    for b in ("200w", "212n", "360m", "480m")
]
dec = "https://www.legacysurvey.org/viewer/fits-cutout?ra=180.402&dec=-65.147&layer=decaps2&pixscale=0.262&size=1800&bands=griz"


def download(f):
    url = dec if f == "decaps2.fits" else base + f
    path = Path("cache") / f
    if path.exists():
        return
    tmp = path.with_suffix(".partial")
    size = (
        int(
            requests.get(url, headers={"Range": "bytes=0-1"}, stream=True, timeout=90)
            .headers["Content-Range"]
            .split("/")[-1]
        )
        if f in files
        else 0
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
                    headers={"Range": f"bytes={start}-{end}"} if f in files else {},
                    timeout=120,
                )
                r.raise_for_status()
                if f in files:
                    assert r.headers["Content-Range"] == f"bytes {start}-{end}/{size}"
                    assert len(r.content) == end - start + 1
                with tmp.open("r+b") as out:
                    out.seek(start)
                    out.write(r.content)
                    if f not in files:
                        out.truncate()
                flag.touch()
                return
            except Exception as exc:
                print(f, exc, flush=True)
                if attempt == 4:
                    raise

    starts = list(range(0, size, 33554432)) if f in files else [0]
    with cf.ThreadPoolExecutor(4) as pool:
        list(pool.map(chunk, starts))
    with fits.open(tmp) as h:
        h.verify("exception")
        if f in files:
            assert h["SCI"].shape == h["WHT"].shape
        else:
            assert h[0].header["BANDS"] == "griz" and h[0].shape == (4, 1800, 1800)
    tmp.rename(path)
    for start in starts:
        Path(str(tmp) + str(start)).unlink()
    print(f, "ready", flush=True)


if __name__ == "__main__":
    Path("cache").mkdir(exist_ok=True)
    with cf.ThreadPoolExecutor(5) as pool:
        list(pool.map(download, ["decaps2.fits"] + files))
