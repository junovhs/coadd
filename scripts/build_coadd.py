"""Export the coadd Pages site from the public plates and canonical Studio mirror."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
from html import escape, unescape
import json
from pathlib import Path
import re
from shutil import copyfile, copyfileobj
from subprocess import check_output
from tempfile import TemporaryFile
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from image_metadata import FORMATS, LICENSE, stamp


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PLATES = DOCS / "deep-dives"
STUDIO = DOCS / "lightfield"
ORIGIN = "https://coadd.strangesystems.dev"
PAGES_ORIGIN = "https://junovhs.github.io/coadd"
FORMER_PAGES_ORIGIN = "https://junovhs.github.io/gravscope"
REPOSITORY = "https://github.com/junovhs/coadd"
README = REPOSITORY + "#readme"
UMBRELLA = "https://strangesystems.dev"
PUBLISHER = {"@type": "Organization", "name": "Strange Systems", "url": UMBRELLA}
CREATOR = {"@type": "Person", "name": "Spencer Nunamaker", "url": UMBRELLA}
STUDIO_DESCRIPTION = "Develop astronomical FITS files in your browser with coadd Studio. Stretch images and combine aligned bands into color composites."
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
IMAGE_NS = "http://www.google.com/schemas/sitemap-image/1.1"
CRAWLERS = ("Googlebot", "Googlebot-Image", "Bingbot", "OAI-SearchBot", "PerplexityBot", "ClaudeBot", "Claude-SearchBot", "Applebot")
MAX_ASSET_SIZE = 25 * 1024 * 1024
ASSET_ARCHIVE = REPOSITORY + "/releases/download/coadd-assets-v1/coadd-site-assets-v1.zip"
ASSET_ARCHIVE_SHA256 = "60bea75e330c37003f5b3f597948b1f25d88f1a84fca1f75ea2a1d2f81a385f0"
RENAMED_PLATES = {"orion-nebula": "m42", "io-loki-patera": "loki-patera"}
RESERVED = {"index", "404", "studio", "spotlights", "docs", "assets"}

NAV = f"""<header class="mast">
  <div class="mast-inner">
    <a class="wordmark" href="/">coadd</a>
    <nav class="links" aria-label="Primary">
      <a href="/studio">Studio</a>
      <a href="{README}">GitHub</a>
    </nav>
  </div>
</header>"""
FOOT = f"""<footer class="foot">
  <div class="foot-inner"><a href="{UMBRELLA}">strangesystems.dev</a></div>
</footer>"""
INTRO = "coadd is an open-source astrophotography development tool that runs locally in your browser."
CARD = re.compile(r'<a class="work(?: wide)?" href="deep-dives/([a-z0-9-]+)\.html">(.*?)</a>', re.S)
ASSET_URL = re.compile(r"""(["'`])(?:deep-dives/|\./)?assets/""")
PAGE_METADATA = re.compile(r'<title>.*?</title>|<meta (?:name="(?:description|robots|twitter:[^"]+)"|property="og:[^"]+")[^>]*>|<link rel="canonical"[^>]*>', re.S)
PLATE_SOURCES = {
    "hh-1008": ("HH 1008 pillar in the Carina Nebula (South Pillars)", "Hubble ACS/WFC F658N and JWST NIRCam", "Herbig–Haro object, PCYC 666, dust pillar, F162M, F164N, F444W, F470N, 2006–2025"),
    "bhr-71": ("BHR 71 in Musca", "DECaPS2 DECam and JWST NIRCam", "Bok globule, IRS 1, IRS 2, protostellar outflows"),
    "crab": ("Crab Nebula (M1)", "CFHT MegaCam, Hubble ACS and WFC3, Webb NIRCam and MIRI", "PSR B0531+21, synchrotron wisps, pulsar wind, 2005 time-lapse"),
    "3c-273": ("Quasar 3C 273 (1226+023, J1229+0203)", "NRAO VLBA and Hubble ACS/WFC", "MOJAVE, 15 GHz, F606W, relativistic jet, 1995–2026 time-lapse"),
    "orion-nebula": ("Orion Nebula (M42, NGC 1976)", "Roman WFI and Hubble ACS", "optical, near-infrared, H-alpha, Herbig–Haro objects"),
    "galactic-center": ("Milky Way Galactic Center (Sagittarius A region)", "MeerKAT, Chandra, SOFIA HAWC+ and Pan-STARRS1", "radio, X-rays, far-infrared, optical"),
    "mrc-0600-399": ("MRC 0600-399 in Abell 3376", "Euclid, DECam, MeerKAT and Chandra", "optical, near-infrared, radio, X-rays"),
    "ngc-6365": ("Overlapping spiral galaxies NGC 6365 (Arp 30)", "Euclid VIS and NISP", "optical, near-infrared, Pan-STARRS1"),
    "abell-3376": ("Abell 3376 galaxy cluster merger", "Euclid, DECam and MeerKAT", "optical, near-infrared, radio relics"),
    "eso-300-014": ("Magellanic spiral ESO 300-014 (PGC 11812)", "Euclid VIS and DECam", "optical, star formation, LEDA 11812"),
    "io-loki-patera": ("Loki Patera on Io (Jupiter I)", "Juno’s JunoCam and JIRAM", "visible light, thermal infrared, 4.78 µm, Perijove 58"),
    "wisea-j060207": ("Crescent galaxy WISEA J060207.83−400428.8", "Euclid VIS and NISP", "optical, near-infrared, DECam, MeerKAT"),
}
PLATE_CREDITS = {
    "ngc-6365": "ESA/Euclid DR1-Foundation MER (NASA/IPAC IRSA). Comparison data from Pan-STARRS1 and SDSS DR18. Processing by Spencer Nunamaker.",
    "wisea-j060207": "ESA/Euclid DR1. Comparison data from DESI Legacy Imaging Surveys / DECam and radio data from SARAO MeerKAT. Processing by Spencer Nunamaker.",
}
PLATE_TITLES = {
    "orion-nebula": "Orion Nebula (M42) Timelapse: Hubble and Roman · coadd",
    "ngc-6365": "NGC 6365 (Arp 30) in Euclid Light · coadd",
}
IMAGE_DESCRIPTIONS = {
    "hh-1008/jwst_ir-1536.webp": "A long dust pillar ending in a glowing round head among stars, in Webb infrared.",
    "bhr-71/jwst_ir-1536.webp": "Two glowing cavities open into arcs of shocked gas against a field of stars.",
    "galactic-center/complete-768.webp": "Milky Way Galactic Center with MeerKAT radio filaments, Chandra X-rays, SOFIA magnetic-field lines and Pan-STARRS1 starlight.",
    "mrc-0600-399/complete-768.webp": "Bent jets from MRC 0600-399 in Abell 3376, combining MeerKAT, Chandra, Euclid and DECam data.",
    "abell-3376/radio-768.webp": "Blue MeerKAT radio arcs on either side of the Abell 3376 galaxy cluster merger in Euclid and DECam light.",
    "eso-300-014-768.webp": "Star-forming knots in the spiral galaxy ESO 300-014 (PGC 11812), seen by Euclid VIS and DECam.",
    "io-loki-patera/card-800.webp": "Half-lit Io (Jupiter I) with Loki Patera glowing in JunoCam visible light and JIRAM infrared.",
    "io-loki-patera/swath.png": "JIRAM's infrared observation footprint across Io (Jupiter I) around Loki Patera, registered on the JunoCam globe.",
}
# What the picture shows, for the metadata inside image files, where the page
# description talks about the page's controls instead.
IMAGE_CAPTIONS = {
    "hh-1008": "A dust pillar beside the Herbig–Haro jet HH 1008 in the South Pillars of the Carina Nebula, about 7,500 light-years away. Webb infrared shows the dust glowing and young stars inside the pillar’s head.",
    "bhr-71": "BHR 71, a dark cloud of dust and gas in Musca about 600 light-years away, where two newborn stars drive outflows that Webb sees glowing in infrared.",
    "crab": "The Crab Nebula (M1), the expanding remnant of the supernova seen in 1054, with the pulsar wind at its centre, from CFHT, Hubble and Webb observations.",
    "3c-273": "The quasar 3C 273 and its jet, from a Hubble portrait and 30 years of VLBA radio observations of the jet near its core.",
}
MRC_NEIGHBORS = {
    "galaxy-b": "Galaxy B (PGC 18303)",
    "western-spiral": "Western face-on spiral (PGC 75493)",
    "upper-left": "Upper-left elliptical galaxy (PGC 18302)",
    "lower-left": "Lower-left elliptical galaxy (PGC 18301)",
    "above-arc": "Source above the radio arc (WISEA J060206.69−395514.1)",
}
PLATE_DESCRIPTIONS = {
    "orion-nebula": "A 21-year comparison of Hubble and Roman observations reveals moving Herbig–Haro shocks in the Orion Nebula (M42).",
    "galactic-center": "Radio filaments, hot X-ray gas, starlight and magnetic-field orientations trace the Milky Way’s Central Molecular Zone.",
    "mrc-0600-399": "Two radio jets bend nearly 90° beside the X-ray-emitting gas in the galaxy cluster Abell 3376.",
    "abell-3376": "Two giant radio relics mark outgoing shock waves from a merger of galaxy clusters in Columba.",
    "eso-300-014": "Euclid and DECam resolve star-forming knots across the Magellanic spiral ESO 300-014 (PGC 11812).",
    "ngc-6365": "Visible and near-infrared observations resolve the overlapping spiral galaxies of Arp 30 in Draco.",
    "io-loki-patera": "Sunlight and thermal infrared images taken six seconds apart locate the glowing lava lake on Io during Juno’s Perijove 58.",
}


@dataclass(frozen=True)
class Plate:
    title: str
    description: str
    name: str
    instruments: str
    keywords: str
    credit: str
    preview: str
    image: str
    alt: str


def plain(markup):
    return " ".join(unescape(re.sub(r"<[^>]+>", "", markup)).split())


def json_ld(data):
    content = json.dumps({"@context": "https://schema.org", **data}, ensure_ascii=False).replace("<", r"\u003c")
    return f'<script type="application/ld+json">{content}</script>'


def app_schema(image):
    return json_ld({
        "@type": ["SoftwareApplication", "WebApplication"],
        "@id": ORIGIN + "/studio#coadd",
        "name": "coadd",
        "description": INTRO,
        "url": ORIGIN + "/studio",
        "image": ORIGIN + image,
        "applicationCategory": "MultimediaApplication",
        "operatingSystem": "Web Browser",
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": 0, "priceCurrency": "USD"},
        "publisher": PUBLISHER,
        "creator": PUBLISHER,
        "sameAs": REPOSITORY,
    })


def metadata(title, description, route, image, image_alt, page_type="website"):
    canonical = ORIGIN + route
    image_url = ORIGIN + image
    tags = [
        f"<title>{escape(title)}</title>",
        f'<meta name="description" content="{escape(description)}">',
        f'<link rel="canonical" href="{canonical}">',
        f'<meta property="og:type" content="{page_type}">',
        '<meta property="og:site_name" content="coadd">',
        f'<meta property="og:title" content="{escape(title)}">',
        f'<meta property="og:description" content="{escape(description)}">',
        f'<meta property="og:url" content="{canonical}">',
        f'<meta property="og:image" content="{escape(image_url)}">',
        f'<meta property="og:image:alt" content="{escape(image_alt)}">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{escape(title)}">',
        f'<meta name="twitter:description" content="{escape(description)}">',
        f'<meta name="twitter:image" content="{escape(image_url)}">',
        f'<meta name="twitter:image:alt" content="{escape(image_alt)}">',
        '<meta name="robots" content="max-image-preview:large">',
    ]
    return "\n".join(tags)


def shell(head, main, body_class="gs"):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#07080b">
{head}
<link rel="stylesheet" href="/assets/site.css">
</head>
<body class="{body_class}">
<a class="skip" href="#main">Skip to content</a>
{NAV}
{main}
{FOOT}
</body>
</html>
"""


def render_home(cards, slugs, plates):
    grid = []
    for index, (old, body) in enumerate(cards):
        if index < 3:
            body = body.replace('loading="lazy"', 'loading="eager"', 1)
        slug = slugs[old]
        body = re.sub(r'(<img\b[^>]*\balt=")[^"]*"', lambda match: f'{match[1]}{escape(plates[slug].alt)}"', body, count=1)
        grid.append(f'<a class="work" href="/{slug}" id="{slug}">{body}</a>')
    grid = ASSET_URL.sub(r"\1/assets/plates/", "\n".join(grid))
    featured = next(iter(plates.values()))
    head = metadata(
        "coadd · Astronomy Spotlights", "Explore astronomy images made from public telescope observations. Develop your own astrophotography locally with open-source coadd Studio.", "/",
        featured.preview, featured.alt,
    )
    head += "\n" + app_schema(featured.preview)
    head += '\n<meta name="google-site-verification" content="LfLH4d_NiqLwBg5UUs6W8wMbudaz2U5_OJIBr1woyR4">'
    head += """
<style>
  .coadd-home .mast-inner { flex-direction: row; align-items: center; padding-top: 0; }
  .coadd-home .mast nav { margin: 0; padding: 0; }
  .coadd-home .spotlight-intro {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 28rem);
    align-items: center;
    gap: 1.5rem clamp(2rem, 4vw, 5rem);
    padding-block: clamp(2rem, 4vw, 3.5rem) clamp(1.5rem, 3vw, 2.5rem);
  }
  .spotlight-intro h1 { font-size: clamp(2.5rem, 1.75rem + 3vw, 4rem); }
  .spotlight-intro p { color: var(--lb-text-2); margin-top: .55rem; }
  .spotlight-intro .spotlight-studio {
    border-inline-start: 1px solid var(--lb-line);
    padding-inline-start: 1.5rem;
  }
  .spotlight-intro .spotlight-studio p { margin-top: 0; }
  .spotlight-intro .spotlight-action {
    display: inline-flex;
    align-items: center;
    gap: .65rem;
    margin-top: .85rem;
    padding: .45rem .85rem;
    border: 1px solid var(--lb-line);
    border-radius: 4px;
    color: var(--lb-text);
    text-decoration: none;
    font-size: .9rem;
    font-weight: 600;
  }
  .spotlight-intro .spotlight-action:hover { border-color: var(--lb-gold); color: var(--lb-gold); }
  @media (max-width: 720px) {
    .coadd-home .spotlight-intro { grid-template-columns: 1fr; gap: 1.15rem; }
    .spotlight-intro .spotlight-studio { border: 0; padding: 0; }
  }
  .coadd-home .section.spotlight-grid { padding-top: 0; }
</style>"""
    return shell(head, f"""<main id="main">
  <header class="wrap spotlight-intro">
    <div>
      <h1>Spotlights</h1>
      <p>Astronomy plates made from public telescope observations.</p>
    </div>
    <div class="spotlight-studio">
      <p>{INTRO} Files never leave your machine.</p>
      <a class="spotlight-action" href="/studio">Open Studio <span aria-hidden="true">→</span></a>
    </div>
  </header>
  <section class="section tight spotlight-grid" aria-label="Spotlight plates">
    <div class="wrap"><div class="works spots">{grid}</div></div>
  </section>
</main>""", body_class="gs coadd-home")


def plate_metadata(page, card, source, output):
    title = re.search(r"<title>(.*?)</title>", page, re.S)[1]
    description = plain(re.search(r'<meta name="description" content="([^"]+)"', page)[1])
    preview = re.search(r'<meta property="og:image" content="([^"]+)"', page)[1].removeprefix(ORIGIN)
    name, instruments, keywords = PLATE_SOURCES.get(source, (
        plain(re.search(r'<span class="kicker">(.+?)</span>', card, re.S)[1]),
        ", ".join(plain(band) for band in re.findall(r'<span class="band-chip [^"]+">(.+?)</span>', card)),
        "",
    ))
    source_credit = re.search(r'<p class="(?:credit-line|iov-credit)">(.*?)</p>', page, re.S)
    credit = PLATE_CREDITS.get(source) or (plain(source_credit[1]) if source_credit else "")
    if not instruments or not credit:
        raise ValueError(f"{source} needs named instruments and a publication credit")

    downloads = re.findall(r'<a data-size="(?:full|8k|4k)"[^>]* href="(/assets/plates/[^"]+)"', page)
    image = next((path for path in downloads if (output / path.lstrip("/")).is_file()), preview)
    image = {
        "io-loki-patera": "/assets/plates/io-loki-patera/io-loki-patera-1600.jpg",
        "wisea-j060207": "/assets/plates/wisea-j060207/portrait-90.webp",
    }.get(source, image)
    for path in (preview, image):
        if not path.startswith("/assets/plates/") or not (output / path.lstrip("/")).is_file():
            raise ValueError(f"{source} references an unavailable discovery image: {path}")

    return Plate(PLATE_TITLES.get(source, plain(title)), PLATE_DESCRIPTIONS.get(source, description), name, instruments, keywords,
                 credit, preview, image, f"{name} from {instruments}")


def plate_schema(plate, slug):
    url = ORIGIN + "/" + slug
    details = {
        "name": plate.name,
        "description": plate.description,
        "creditText": plate.credit,
        "keywords": ", ".join(filter(None, (plate.name, plate.instruments, plate.keywords))),
        "creator": CREATOR,
    }
    return json_ld({"@graph": [
        {"@type": "CreativeWork", "@id": url + "#plate", "url": url, **details,
         "publisher": PUBLISHER, "image": {"@id": url + "#image"}},
        {"@type": "ImageObject", "@id": url + "#image", **details,
         "contentUrl": ORIGIN + plate.image, "thumbnailUrl": ORIGIN + plate.preview,
         "license": LICENSE, "acquireLicensePage": url,
         "copyrightNotice": f"Spencer Nunamaker. CC BY 4.0. {plate.credit}",
         "representativeOfPage": True},
    ]})


def render_plate(source, slug, slugs, large_downloads, viewer_scripts):
    page = (PLATES / f"{source}.html").read_text(encoding="utf-8")
    page = page.replace(FORMER_PAGES_ORIGIN + "/", PAGES_ORIGIN + "/")
    page = re.sub(r'<header class="mast">.*?</header>', lambda _: NAV, page, count=1, flags=re.S)
    page = re.sub(r'<footer class="foot">.*?</footer>', lambda _: FOOT, page, count=1, flags=re.S)
    page = re.sub(
        r'(href="|content=")' + re.escape(PAGES_ORIGIN + "/") + r'deep-dives/[a-z0-9-]+\.html"',
        lambda match: f'{match[1]}{ORIGIN}/{slug}"',
        page,
    )
    page = page.replace(f"{PAGES_ORIGIN}/deep-dives/assets/", f"{ORIGIN}/assets/plates/")
    page = ASSET_URL.sub(r"\1/assets/plates/", page)
    for name in ("vendor/", "io-loki-patera.css", "wisea-j060207.css"):
        page = page.replace(f'"{name}', f'"/assets/plates/{name}')
    for name, asset in viewer_scripts.items():
        page = re.sub(rf'src="{re.escape(name)}(?:\?[^"]*)?"', f'src="/assets/plates/{asset}"', page)
    page = page.replace("../gs.css", "/assets/site.css")
    page = page.replace("../story-viewer.js", "/assets/story-viewer.js")
    for filename in large_downloads:
        page = page.replace(
            f'"/assets/plates/{filename}"',
            f'"{PAGES_ORIGIN}/deep-dives/assets/{filename}"',
        )
    for old, new in slugs.items():
        page = re.sub(rf'href="{old}\.html(?=["?#])', f'href="/{new}', page)
        page = page.replace(f"../gallery.html#{old}", f"/#{new}")
    for filename in ("gallery.html", "case-studies.html", "index.html"):
        page = page.replace(f'href="../{filename}"', 'href="/"')
    page = re.sub(r'href="\.\./lightfield/(?:\?[^"]*)?"', 'href="/studio"', page)
    page = page.replace(">Lightfield</a>", ">coadd</a>")
    page = page.replace("—Gravscope’s browser-native astrophotography studio—", "")
    descriptions = IMAGE_DESCRIPTIONS.copy()
    if source == "mrc-0600-399":
        for cutout, subject in MRC_NEIGHBORS.items():
            path = f"mrc-0600-399/figures/nb-{cutout}"
            context = f"{subject} in the MRC 0600-399 field in Euclid and DECam light"
            descriptions[f"{path}.webp"] = f"{context}."
            descriptions[f"{path}-layers.webp"] = f"{context}, with MeerKAT radio and Chandra X-rays overlaid."
    page = re.sub(
        r'(<img\b[^>]*\bsrc="/assets/plates/([^"]+)"[^>]*\balt=")"',
        lambda match: f'{match[1]}{escape(descriptions.get(match[2], ""))}"',
        page,
    )
    return page.replace("Project Lookback", "coadd").replace("Gravscope", "coadd")


def studio_page(featured, featured_route):
    page = (STUDIO / "index.html").read_text(encoding="utf-8")
    page = page.replace(
        "<title>Studio · coadd</title>",
        metadata("coadd Studio · Browser FITS Image Processing", STUDIO_DESCRIPTION, "/studio",
                 featured.preview, featured.alt) + "\n" + app_schema(featured.preview),
    )
    page = page.replace("<body>", "<body data-local-only>")
    page = page.replace("<main>", f"""<main>
  <noscript>
    <p>{STUDIO_DESCRIPTION} Enable JavaScript to work with FITS files.</p>
    <figure>
      <a href="/{featured_route}"><img src="{escape(featured.preview)}" alt="{escape(featured.alt)}" width="480"></a>
      <figcaption>{escape(featured.credit)}</figcaption>
    </figure>
  </noscript>""", 1)
    return re.sub(r'(href|src)="(?=(?:studio\.|credit\.schema))', r'\1="/assets/studio/', page)


def published_images(page, plate):
    """The plate's own image files a visitor can download or that search engines are pointed to."""
    linked = re.findall(r'href="/assets/plates/([^"?#]+)(?:[?#][^"]*)?"', page)
    hero = re.findall(r'<img\b[^>]*fetchpriority="high"[^>]*src="/assets/plates/([^"?#]+)(?:[?#][^"]*)?"', page)
    hero += re.findall(r'<img\b[^>]*src="/assets/plates/([^"?#]+)(?:[?#][^"]*)?"[^>]*fetchpriority="high"', page)
    hero += re.findall(r'<img\b[^>]*\bdata-publish\b[^>]*src="/assets/plates/([^"?#]+)(?:[?#][^"]*)?"', page)
    named = [path.removeprefix("/assets/plates/") for path in (plate.preview, plate.image)]
    return [path for path in dict.fromkeys(linked + hero + named) if Path(path).suffix.lower() in FORMATS]


def stamp_plate_images(output, page, plate, slug, source):
    """Embed who made the image, what it shows and its CC BY 4.0 licence in each published file."""
    year = last_modified(f"docs/deep-dives/{source}.html")[:4]
    fields = {
        "title": plate.name,
        "description": IMAGE_CAPTIONS.get(source, plate.description),
        "creator": CREATOR["name"],
        "credit": f"{CREATOR['name']} / coadd",
        "rights": f"© {year} {CREATOR['name']}. Licensed under CC BY 4.0. {plate.credit}",
        "url": f"{ORIGIN}/{slug}",
        "keywords": [plate.name, *re.split(r",\s*", plate.instruments + ", " + plate.keywords)],
        "source": plate.instruments,
        "year": year,
    }
    stamped = []
    for path in published_images(page, plate):
        target = output / "assets" / "plates" / path
        if target.is_file():
            stamp(target, fields, f"{plate.name}. {fields['rights']} {fields['url']}")
            stamped.append(path)
    return stamped


def last_modified(*paths):
    args = ("git", "log", "-1", "--format=%cs")
    history = check_output((*args, "--", *paths), cwd=ROOT, text=True).strip()
    return history or check_output(args, cwd=ROOT, text=True).strip()


def write_discovery_files(output, plates, slugs):
    sitemap = ET.Element("urlset", {"xmlns": SITEMAP_NS, "xmlns:image": IMAGE_NS})
    builder = "scripts/build_coadd.py"
    dates = {
        "/": last_modified("docs/case-studies.html", "docs/deep-dives", builder),
        "/studio": last_modified("docs/lightfield", "docs/case-studies.html", builder),
    }
    for source, slug in slugs.items():
        dates["/" + slug] = last_modified(
            f"docs/deep-dives/{source}.html", f"docs/deep-dives/assets/{source}",
            f"docs/deep-dives/assets/{source}-*", builder,
        )
    for route, date in dates.items():
        entry = ET.SubElement(sitemap, "url")
        ET.SubElement(entry, "loc").text = ORIGIN + route
        ET.SubElement(entry, "lastmod").text = date
        if route[1:] in plates:
            plate = plates[route[1:]]
            for path in dict.fromkeys((plate.image, plate.preview)):
                image = ET.SubElement(entry, "image:image")
                ET.SubElement(image, "image:loc").text = ORIGIN + path
                ET.SubElement(image, "image:title").text = plate.name
                ET.SubElement(image, "image:caption").text = plate.description
    ET.indent(sitemap)
    ET.ElementTree(sitemap).write(output / "sitemap.xml", encoding="utf-8", xml_declaration=True)

    robots = "\n\n".join(f"User-agent: {bot}\nAllow: /" for bot in ("*", *CRAWLERS))
    (output / "robots.txt").write_text(f"{robots}\n\nSitemap: {ORIGIN}/sitemap.xml\n", encoding="utf-8")

    lines = [
        "# coadd", "",
        "> coadd is an open-source, local-first browser tool for developing astrophotography. Strange Systems publishes the tool and a collection of astronomy plates made from public telescope observations.",
        "", "## Site", "",
        f"- [Spotlights]({ORIGIN}/): Astronomy plates with observation credits and processing notes.",
        f"- [Studio]({ORIGIN}/studio): Browser workspace for developing FITS images.",
        f"- [GitHub repository]({REPOSITORY}): Source code and documentation.",
        "", "## Spotlight plates", "",
    ]
    for slug, plate in plates.items():
        lines.append(f"- [{plate.name}]({ORIGIN}/{slug}): {plate.description} Data from {plate.instruments}.")
    (output / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def copy_tree(source, destination, max_size):
    oversized = set()
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        if path.stat().st_size > max_size:
            oversized.add(relative.as_posix())
            continue
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(path, target)
    return oversized


def copy_plate_assets(destination):
    source = PLATES / "assets"
    oversized = copy_tree(source, destination, MAX_ASSET_SIZE)
    archived_tile = source / "abell-3376/optical-native_files/0/0_0.webp"
    if archived_tile.is_file():
        return oversized

    digest = sha256()
    with TemporaryFile() as downloaded:
        with urlopen(ASSET_ARCHIVE, timeout=60) as response:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                downloaded.write(chunk)
        if digest.hexdigest() != ASSET_ARCHIVE_SHA256:
            raise ValueError("The Coadd site asset archive failed its SHA-256 check")
        with ZipFile(downloaded) as archive:
            for item in archive.infolist():
                if item.is_dir():
                    continue
                path = Path(item.filename).relative_to("docs/deep-dives/assets")
                if item.file_size > MAX_ASSET_SIZE:
                    oversized.add(path.as_posix())
                    continue
                target = destination / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as data, target.open("wb") as output:
                    copyfileobj(data, output)
    return oversized


def build(output):
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    cards = CARD.findall((DOCS / "case-studies.html").read_text(encoding="utf-8"))
    slugs = {source: RENAMED_PLATES.get(source, source) for source, _ in cards}
    if not slugs or len(set(slugs.values())) != len(cards) or RESERVED.intersection(slugs.values()):
        raise ValueError("The Spotlight index contains missing, duplicate or reserved plate routes")
    if set(slugs) != {path.stem for path in PLATES.glob("*.html")}:
        raise ValueError("Each plate must have exactly one card in the Spotlight index")

    asset_dir = output / "assets"
    plate_dir = asset_dir / "plates"
    large_downloads = copy_plate_assets(plate_dir)
    copy_tree(PLATES / "vendor", plate_dir / "vendor", MAX_ASSET_SIZE)
    viewer_scripts = {}
    for path in sorted(PLATES.iterdir()):
        if path.suffix == ".js":
            # The standalone viewers resolve their media against the document URL.
            script = ASSET_URL.sub(r"\1/assets/plates/", path.read_text(encoding="utf-8"))
            content = script.encode("utf-8")
            version = sha256(content).hexdigest()[:12]
            asset = f"{path.stem}.{version}.js"
            (plate_dir / asset).write_bytes(content)
            viewer_scripts[path.name] = asset
        elif path.suffix == ".css":
            copyfile(path, plate_dir / path.name)
    for source, destination in (("gs.css", "site.css"), ("story-viewer.js", "story-viewer.js")):
        copyfile(DOCS / source, asset_dir / destination)

    studio_dir = asset_dir / "studio"
    studio_dir.mkdir()
    for path in sorted(STUDIO.iterdir()):
        if path.suffix in {".css", ".js", ".json"}:
            copyfile(path, studio_dir / path.name)

    pages = {}
    plates = {}
    for source, card in cards:
        slug = slugs[source]
        page = render_plate(source, slug, slugs, large_downloads, viewer_scripts)
        plate = plate_metadata(page, card, source, output)
        plates[slug] = plate
        head = metadata(plate.title, plate.description, "/" + slug, plate.preview, plate.alt, "article")
        page = PAGE_METADATA.sub("", page)
        page = page.replace("</head>", head + "\n" + plate_schema(plate, slug) + "\n</head>", 1)
        primary = re.search(r'<img\b(?=[^>]*fetchpriority="high")[^>]*>', page)
        primary = primary or re.search(r'<img\b[^>]*>', page)
        if not primary:
            raise ValueError(f"{slug} needs a static plate image")
        image_tag = primary[0].replace('alt="', f'alt="{escape(plate.alt)}. ', 1)
        page = page[:primary.start()] + image_tag + page[primary.end():]
        pages[slug] = page
        stamped = stamp_plate_images(output, page, plate, slug, source)
        if not stamped:
            raise ValueError(f"{slug} has no published image to credit")
    featured = next(iter(plates))
    pages["index"] = render_home(cards, slugs, plates)
    pages["studio"] = studio_page(plates[featured], featured)
    pages["404"] = shell(
        "<title>Page not found · coadd</title>",
        '<main id="main" class="wrap"><h1>Page not found</h1><p><a href="/">Spotlights</a></p></main>',
    )
    for slug, page in pages.items():
        (output / f"{slug}.html").write_text(page, encoding="utf-8")
    write_discovery_files(output, plates, slugs)

    redirects = {
        "/spotlights": "/", "/spotlights/": "/", "/case-studies.html": "/",
        "/gallery.html": "/", "/lightfield": "/studio", "/lightfield/": "/studio",
    }
    for old, slug in slugs.items():
        redirects[f"/deep-dives/{old}.html"] = f"/{slug}"
        redirects[f"/deep-dives/{old}"] = f"/{slug}"
        for alias in {old, slug}:
            for suffix in ("", "/", ".html"):
                redirects[f"/spotlights/{alias}{suffix}"] = f"/{slug}"
        if old != slug:
            redirects[f"/{old}"] = f"/{slug}"
    (output / "_redirects").write_text(
        "".join(f"{route} {target} 301\n" for route, target in sorted(redirects.items())),
        encoding="utf-8",
    )
    print(f"Built {len(slugs)} plates, the Spotlights grid and Studio in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="empty directory for the Cloudflare Pages upload")
    build(parser.parse_args().output)
