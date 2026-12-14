"""Download a bounded half hour from JAXA DARTS. Re-run to resume."""

import requests, re, concurrent.futures, time, io
from pathlib import Path
from astropy.io import fits

base = "https://darts.isas.jaxa.jp/pub/hinode/sot/level0/2007/02/19/FG/H1900/"
out = Path("raw")
out.mkdir(exist_ok=True)
names = sorted(
    re.findall(
        'href="(FG20070219_19[012][0-9][^"]+fits)"', requests.get(base, timeout=40).text
    )
)
assert len(names) == 322, len(names)


def pull(name):
    path = out / name
    if path.exists():
        return
    for k in range(5):
        try:
            res = requests.get(base + name, timeout=30)
            res.raise_for_status()
            with fits.open(io.BytesIO(res.content)) as f:
                assert f[0].data.shape == (512, 512)
            path.write_bytes(res.content)
            return
        except Exception:
            if k == 4:
                raise
            time.sleep(2**k)


with concurrent.futures.ThreadPoolExecutor(6) as pool:
    list(pool.map(pull, names))
print(len(names), "files")
