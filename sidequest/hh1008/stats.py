from common import *
from hashlib import sha256


def digest(path):
    with open(path, "rb") as f:
        s = sha256()
        for c in iter(lambda: f.read(1 << 23), b""):
            s.update(c)
    return s.hexdigest()


with open(out / "inputs.csv", "w") as f:
    wr = csv.writer(f)
    wr.writerow(
        "file url bytes sha256 date_obs reduced software units width height native_valid Nstar median_px median_mas".split()
    )
    for i in [*range(10), "R", "I"]:
        d = json.load(open(out / f"fit{i}.json"))
        path = out / "cache" / d["file"]
        url = (
            base.format("JWST" if i in range(4) else "HST") + path.name
            if type(i) == int
            else "https://skyview.gsfc.nasa.gov/current/cgi/runquery.pl?Position=161.16552,-59.96464&Survey=DSS2+"
            + ("Red" if i == "R" else "IR")
            + "&Coordinates=J2000&Projection=Tan&Pixels=480&Size=0.13333333333333333&Return=FITS"
        )
        with fits.open(path) as hd:
            h = hd[0].header
            a = hd[1 if type(i) == int else 0].header
            assert a["BITPIX"] == -32
            wr.writerow(
                [
                    path.name,
                    url,
                    path.stat().st_size,
                    digest(path),
                    h.get("DATE-OBS", "plate"),
                    h.get("DATE"),
                    h.get(
                        "CAL_VER",
                        next(
                            (
                                v.strip()
                                for v in h.get("HISTORY", [])
                                if "AstroDrizzle Version" in v
                            ),
                            "SkyView" if not isinstance(i, int) else "ACS DRC",
                        ),
                    ),
                    a.get("BUNIT", "density"),
                    a["NAXIS1"],
                    a["NAXIS2"],
                    d.get("native_fraction", 1),
                    d["n"],
                    d["median_px"],
                    d["median_px"] * scale * 1000,
                ]
            )
mask = np.zeros((H, W), "uint8")
for i, n in enumerate(names):
    mask += np.isfinite(read(n)).astype("uint8") << i
save("valid", mask, "bitmask")
print("four", ((mask & 15) == 15).sum(), "six", (mask == 63).sum())
with open(out / "targets.reg", "w") as f:
    print("# Region file format: DS9 version 4.1\nicrs", file=f)
    for (x, y), label in [
        (head, "PCYC 666"),
        (bow, "HH 1008 apex region"),
        ((2844.46, 10297.47), "HH 1166 northern excess"),
    ]:
        ra, dec = grid.all_pix2world(x, y, 0)
        print(
            f'circle({ra:.8f},{dec:.8f},1.0") # color=yellow text={{{label}}}', file=f
        )
    for row in csv.DictReader(open(out / "sources.csv")):
        name = row["id"]
        label = " text={" + name + "}" if int(name[1:]) <= 12 else ""
        print(
            f'circle({row["ra_deg"]},{row["dec_deg"]},0.25") # color=cyan' + label,
            file=f,
        )
