"""Check served routes, metadata, redirects and local assets of a coadd deployment."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
import json
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET


ORIGIN = "https://coadd.strangesystems.dev"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "i": "http://www.google.com/schemas/sitemap-image/1.1"}
LIMITS = re.compile(r"\b(noindex|noarchive|nocache|nosnippet)\b", re.I)
PLATES = (
    "/crab", "/3c-273", "/m42", "/galactic-center", "/mrc-0600-399", "/ngc-6365",
    "/abell-3376", "/eso-300-014", "/loki-patera", "/wisea-j060207", "/hh-1008",
)


class Page(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.links = set()
        self.canonical = None
        self.open_graph = {}
        self.meta = {}
        self.image_alts = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("rel") == "canonical":
            self.canonical = attrs["href"]
            return
        property_name = attrs.get("property", "")
        if property_name.startswith("og:"):
            self.open_graph[property_name] = attrs["content"]
        if tag == "meta" and "name" in attrs:
            self.meta[attrs["name"]] = attrs.get("content", "")
        if tag == "img" and attrs.get("src"):
            self.image_alts.append(attrs.get("alt", ""))
        self.links.update(attrs[key] for key in ("src", "href", "poster") if attrs.get(key))


class KeepRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, reason, headers, new_url):
        return None


def check(base):
    client = build_opener()
    no_redirect = build_opener(KeepRedirect)
    for opener in (client, no_redirect):
        opener.addheaders = [("User-Agent", "coadd-site-check/1.0")]
    targets = set()
    with client.open(base + "/sitemap.xml", timeout=20) as response:
        assert response.headers.get_content_type() in {"application/xml", "text/xml"}
        sitemap = ET.parse(response)
    entries = {entry.findtext("s:loc", namespaces=NS): entry for entry in sitemap.findall("s:url", NS)}
    assert all(url.startswith(ORIGIN + "/") for url in entries), entries.keys()
    assert {ORIGIN + route for route in ("/", "/studio", *PLATES)} <= entries.keys()
    plate_routes = {url.removeprefix(ORIGIN) for url in entries} - {"/", "/studio"}
    with client.open(base + "/robots.txt", timeout=20) as response:
        robots = response.read().decode("utf-8")
        assert response.headers.get_content_type() == "text/plain"
    for bot in ("*", "Googlebot", "Bingbot", "OAI-SearchBot", "PerplexityBot", "ClaudeBot", "Applebot"):
        assert f"User-agent: {bot}\nAllow: /" in robots.replace("\r\n", "\n"), bot
    assert f"Sitemap: {ORIGIN}/sitemap.xml" in robots
    with client.open(base + "/llms.txt", timeout=20) as response:
        llms = response.read().decode("utf-8")
        assert response.headers.get_content_type() == "text/plain"
    assert llms.startswith("# coadd") and "https://github.com/junovhs/coadd" in llms

    titles, descriptions = set(), set()
    for route in ("/", "/studio", *sorted(plate_routes)):
        canonical = ORIGIN + route
        entry = entries[canonical]
        assert date.fromisoformat(entry.findtext("s:lastmod", namespaces=NS)) <= date.today(), route
        assert f"]({canonical})" in llms, route
        with client.open(base + route, timeout=20) as response:
            assert response.geturl() == base + route, response.geturl()
            assert not LIMITS.search(response.headers.get("X-Robots-Tag", "")), route
            markup = response.read().decode("utf-8")
        page = Page(markup)
        assert page.canonical == canonical, (route, page.canonical)
        assert page.open_graph.get("og:url") == canonical, route
        assert page.open_graph.get("og:site_name") == "coadd", route
        title, = re.findall(r"<title>(.*?)</title>", markup)
        assert title and title not in titles and "Project Lookback" not in markup, route
        titles.add(title)
        description = page.meta["description"]
        assert description and description not in descriptions, route
        descriptions.add(description)
        assert not LIMITS.search(page.meta["robots"]), route
        assert all(page.open_graph.get("og:" + name) for name in ("title", "description", "image", "url")), route
        assert page.meta.get("twitter:card") == "summary_large_image", route
        assert page.meta.get("twitter:image") == page.open_graph["og:image"], route
        assert "<h1" in markup and page.image_alts, route
        schema, = re.findall(r'<script type="application/ld\+json">(.*?)</script>', markup, re.S)
        schema = json.loads(schema)
        assert schema["@context"] == "https://schema.org", route
        image_urls = set()
        if route in {"/", "/studio"}:
            assert "WebApplication" in schema["@type"] and schema["url"] == ORIGIN + "/studio", route
            assert schema["isAccessibleForFree"] and schema["offers"]["price"] == 0, route
        else:
            nodes = {node["@type"]: node for node in schema["@graph"]}
            image = nodes["ImageObject"]
            assert nodes["CreativeWork"]["image"]["@id"] == image["@id"], route
            assert image["creator"]["name"] and image["creditText"] and image["keywords"], route
            assert any(alt.startswith(image["name"]) for alt in page.image_alts), route
            for item in entry.findall("i:image", NS):
                image_urls.add(item.findtext("i:loc", namespaces=NS))
                assert item.findtext("i:title", namespaces=NS) == image["name"], route
                assert item.findtext("i:caption", namespaces=NS) == image["description"], route
            assert {image["contentUrl"], image["thumbnailUrl"]} == image_urls, route
        if route == "/":
            assert '<body class="gs coadd-home">' in markup
            assert plate_routes.issubset(page.links), page.links
            assert "/studio" in page.links and "Files never leave your machine" in markup
            assert "https://github.com/junovhs/coadd#readme" in page.links
            assert "https://strangesystems.dev" in page.links
        elif route == "/studio":
            assert "data-local-only" in markup and 'id="open-fits"' in markup
            assert any(link.startswith("/assets/studio/studio.js") for link in page.links)
        else:
            assert "<main" in markup and "og:image" in page.open_graph, route
        if route == "/crab":
            film = "/assets/plates/crab/film.gif"
            assert f'<img src="{film}"' in markup and f'href="{film}" download' in markup
            assert "<video" not in markup and ".mp4" not in markup
        for link in page.links | image_urls | {page.open_graph["og:image"]}:
            # Canonical-origin metadata is tested against the same local deployment.
            link = link.removeprefix(ORIGIN)
            resolved = urldefrag(urljoin(base + route, link))[0]
            if urlsplit(resolved).netloc == urlsplit(base).netloc:
                targets.add(resolved)

    for route, destination in (
        ("/spotlights", "/"), ("/spotlights/orion-nebula", "/m42"),
        ("/spotlights/loki-patera", "/loki-patera"),
        ("/deep-dives/io-loki-patera.html", "/loki-patera"),
        ("/lightfield/", "/studio"), ("/docs", None), ("/missing-plate", None),
    ):
        try:
            with no_redirect.open(base + route, timeout=20):
                raise AssertionError(f"{route} unexpectedly returned a successful response")
        except HTTPError as error:
            with error:
                if destination:
                    assert error.code == 301, (route, error.code)
                    assert urljoin(base, error.headers["Location"]) == base + destination
                else:
                    assert error.code == 404, (route, error.code)

    def check_target(target):
        try:
            with client.open(Request(target, method="HEAD"), timeout=20):
                return None
        except HTTPError as error:
            with error:
                return f"{error.code} {target}"

    with ThreadPoolExecutor(max_workers=12) as executor:
        broken = [result for result in executor.map(check_target, sorted(targets)) if result]
    assert not broken, "\n" + "\n".join(broken)
    print(f"Verified {len(plate_routes)} plate routes, Spotlights, Studio, discovery files, redirects, 404s and {len(targets)} local URLs.")


if __name__ == "__main__":
    check(sys.argv[1].rstrip("/"))
