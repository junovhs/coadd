from common import *
import requests

for band in "RI":
    f = out / "cache" / ("DSS2" + band + ".fits")
    if not f.exists():
        r = requests.get(
            "https://skyview.gsfc.nasa.gov/current/cgi/runquery.pl",
            params=dict(
                Position="161.16552,-59.96464",
                Survey="DSS2 " + dict(B="Blue", R="Red", I="IR")[band],
                Coordinates="J2000",
                Projection="Tan",
                Pixels=480,
                Size=480 / 3600,
                Return="FITS",
            ),
            timeout=120,
        )
        r.raise_for_status()
        assert r.content.startswith(b"SIMPLE"), r.text[:100]
        f.write_bytes(r.content)
    a = fits.getdata(f)
    assert a.dtype == ">f4"
    print(band, np.percentile(a, [0, 50, 99, 100]))
