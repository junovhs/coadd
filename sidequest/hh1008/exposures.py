"""Range-read the SCI and DQ planes of every PID 5408 obs 20 NIRCam exposure (CRF).

clean.py uses them to refill pixels the i2d mosaics left empty. Only the primary
header, SCI header, SCI data and DQ data are read (~34 MB of each ~117 MB file).
Output: out/cache/exposures/<name>.npz with sci, dq, header (SCI), filt, pupil.
"""

import concurrent.futures as cf
import json
from pathlib import Path

import numpy as np
import requests
from astropy.io import fits

from fetch import base

# MAST obsids of the four L3 products (F162M, F164N, F444W, F470N)
OBSIDS = "278205356,278205305,278205386,278205257"
DEST = Path("out/cache/exposures")
N = 2048 * 2048 * 4


def listing():
    req = {
        "service": "Mast.Caom.Products",
        "format": "json",
        "pagesize": 2000,
        "page": 1,
        "params": {"obsid": OBSIDS},
    }
    r = requests.post(
        "https://mast.stsci.edu/api/v0/invoke", data={"request": json.dumps(req)}, timeout=300
    )
    r.raise_for_status()
    return sorted(
        {
            d["productFilename"]
            for d in r.json()["data"]
            if d["productSubGroupDescription"] == "ANNNN_CRF"
        }
    )


def span(url, a, b):
    for attempt in range(5):
        try:
            r = requests.get(url, headers={"Range": f"bytes={a}-{b - 1}"}, timeout=600)
            r.raise_for_status()
            assert len(r.content) == b - a
            return r.content
        except Exception as exc:
            print(url, exc, flush=True)
            if attempt == 4:
                raise


def header_length(buf):
    for i in range(0, len(buf), 2880):
        for j in range(i, i + 2880, 80):
            if buf[j : j + 8] == b"END     ":
                return i + 2880
    raise ValueError("no END card")


def pad(n):
    return (n + 2879) // 2880 * 2880


def get(name):
    out = DEST / (name + ".npz")
    if out.exists():
        return
    url = base.format("JWST") + name
    head = span(url, 0, 400000)
    p = header_length(head)
    primary = fits.Header.fromstring(head[:p].decode("latin1"))
    s = header_length(head[p:])
    sci_header = fits.Header.fromstring(head[p : p + s].decode("latin1"))
    sci0 = p + s
    err = sci0 + pad(N)
    err_len = header_length(span(url, err, err + 40000))
    dq = err + err_len + pad(N)
    dq_head = span(url, dq, dq + 40000)
    dq_len = header_length(dq_head)
    assert sci_header["EXTNAME"] == "SCI"
    assert fits.Header.fromstring(dq_head[:dq_len].decode("latin1"))["EXTNAME"] == "DQ"
    sci = np.frombuffer(span(url, sci0, sci0 + N), ">f4").reshape(2048, 2048)
    flags = np.frombuffer(span(url, dq + dq_len, dq + dq_len + N), ">u4").reshape(2048, 2048)
    tmp = out.with_suffix(".partial.npz")
    np.savez(
        tmp,
        sci=sci.astype("<f4"),
        dq=flags.astype("<u4"),
        header=sci_header.tostring(),
        filt=primary["FILTER"],
        pupil=primary["PUPIL"],
    )
    tmp.rename(out)
    print(name, "ready", flush=True)


if __name__ == "__main__":
    DEST.mkdir(parents=True, exist_ok=True)
    names = listing()
    print(len(names), "exposures", flush=True)
    with cf.ThreadPoolExecutor(6) as pool:
        list(pool.map(get, names))
