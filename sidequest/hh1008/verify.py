from common import *
from PIL import Image

for f in files:
    with fits.open(out / "cache" / f) as hd:
        hd.verify("exception")
        assert hd["SCI"].header["BITPIX"] == -32
        assert hd["SCI"].shape == hd["WHT"].shape
        assert str(hd[0].header.get("PROPOSID", "")).lstrip("0") != "17836"
for n in [*names, "DSS2R", "DSS2I", "FeII", "H2"]:
    a, h = fits.getdata(out / (n + ".fits"), header=True)
    assert a.shape == (H, W) and a.dtype == ">f4"
    assert np.isfinite(a).sum() > 40e6
    assert abs(WCS(h).pixel_scale_matrix[1, 1] * 3600 - scale) < 1e-7
    assert (
        np.max(
            abs(
                WCS(h).all_world2pix(grid.all_pix2world([head, bow], 0), 0)
                - [head, bow]
            )
        )
        < 0.001
    )
for n in ["FeII", "H2"]:
    p = np.load(out / (n + "-psfs.npz"))
    for k in p.values():
        assert np.isclose(k.sum(), 1)
    assert fits.getheader(out / (n + ".fits"))["NSTAR"] > 500
rows = list(csv.DictReader(open(out / "sources.csv")))
assert all(max(float(r[k]) for k in ["contrast06", "contrast15"]) < 5 for r in rows)
assert len(list((out / "cache").glob("*.fits"))) == 12
for name, w, h in [("master", 11437, 4732), ("8K", 7680, 4320), ("4K", 3840, 2160)]:
    a = cv2.imread(str(out / (name + ".png")), -1)
    assert a.shape == (h, w, 3) and a.dtype == "uint16" and a.max() < 65535
    print(name, a.shape, a.max())
for n in [1, 2, 3]:
    with Image.open(out / f"Sheet-{n}.png") as im:
        assert im.width == 2724
        im.verify()
print("verified", len(rows), "screened positions")
