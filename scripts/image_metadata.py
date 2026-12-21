"""Embed creator, credit and licence metadata (XMP) into published images.

Writes one standard XMP packet into JPEG, PNG, WebP and GIF files without
re-encoding the pixels, replacing any XMP packet already present. The fields
are the IPTC Photo Metadata properties that Google Images reads (Creator,
Credit Line, Copyright Notice, Web Statement of Rights, Licensor URL) plus the
Creative Commons rights properties.
"""

import struct
import zlib
from pathlib import Path
from xml.sax.saxutils import escape

LICENSE = "https://creativecommons.org/licenses/by/4.0/"
XMP_ID = b"http://ns.adobe.com/xap/1.0/\x00"
FORMATS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def packet(*, title, description, creator, credit, rights, url, keywords, source="", year=""):
    """Build an XMP packet. All arguments are plain text except url (the page URL)."""
    t = lambda value: escape(str(value), {'"': "&quot;"})
    bag = "".join(f"<rdf:li>{t(word)}</rdf:li>" for word in keywords if word)
    body = f"""<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:dc="http://purl.org/dc/elements/1.1/"
    xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/"
    xmlns:xmpRights="http://ns.adobe.com/xap/1.0/rights/"
    xmlns:Iptc4xmpCore="http://iptc.org/std/Iptc4xmpCore/1.0/xmlns/"
    xmlns:plus="http://ns.useplus.org/ldf/xmp/1.0/"
    xmlns:cc="http://creativecommons.org/ns#"
    xmlns:xmp="http://ns.adobe.com/xap/1.0/"
    photoshop:Headline="{t(title)}"
    photoshop:Credit="{t(credit)}"
    photoshop:Source="{t(source)}"
    photoshop:DateCreated="{t(year)}"
    xmpRights:Marked="True"
    xmpRights:WebStatement="{t(LICENSE)}"
    cc:attributionName="{t(creator)}"
    xmp:CreatorTool="coadd">
   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">{t(title)}</rdf:li></rdf:Alt></dc:title>
   <dc:description><rdf:Alt><rdf:li xml:lang="x-default">{t(description)}</rdf:li></rdf:Alt></dc:description>
   <dc:creator><rdf:Seq><rdf:li>{t(creator)}</rdf:li></rdf:Seq></dc:creator>
   <dc:rights><rdf:Alt><rdf:li xml:lang="x-default">{t(rights)}</rdf:li></rdf:Alt></dc:rights>
   <dc:subject><rdf:Bag>{bag}</rdf:Bag></dc:subject>
   <xmpRights:UsageTerms><rdf:Alt><rdf:li xml:lang="x-default">Licensed under CC BY 4.0 ({t(LICENSE)}). Credit: {t(credit)}</rdf:li></rdf:Alt></xmpRights:UsageTerms>
   <cc:license rdf:resource="{t(LICENSE)}"/>
   <cc:attributionURL rdf:resource="{t(url)}"/>
   <Iptc4xmpCore:CreatorContactInfo rdf:parseType="Resource"><Iptc4xmpCore:CiUrlWork>{t(url)}</Iptc4xmpCore:CiUrlWork></Iptc4xmpCore:CreatorContactInfo>
   <plus:Licensor><rdf:Seq><rdf:li rdf:parseType="Resource"><plus:LicensorName>{t(creator)}</plus:LicensorName><plus:LicensorURL>{t(url)}</plus:LicensorURL></rdf:li></rdf:Seq></plus:Licensor>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>"""
    return ('<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>\n' + body
            + '\n<?xpacket end="r"?>').encode("utf-8")


def _jpeg(data, xmp):
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    out, i, inserted = bytearray(data[:2]), 2, False
    segment = b"\xff\xe1" + struct.pack(">H", len(XMP_ID) + len(xmp) + 2) + XMP_ID + xmp
    if len(segment) > 65537:
        raise ValueError("XMP packet too large for one JPEG segment")
    while i < len(data):
        if data[i] != 0xFF:
            raise ValueError("corrupt JPEG marker stream")
        marker = data[i + 1]
        if marker == 0xDA or not (0xE0 <= marker <= 0xEF or marker == 0xFE):
            # First non-APPn segment: put the XMP here, then copy the rest untouched.
            if not inserted:
                out += segment
            out += data[i:]
            return bytes(out)
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        chunk = data[i:i + 2 + length]
        if not (marker == 0xE1 and chunk[4:4 + len(XMP_ID)] == XMP_ID):
            out += chunk
        if marker == 0xE0 and not inserted:  # right after JFIF
            out += segment
            inserted = True
        i += 2 + length
    raise ValueError("JPEG has no image data")


def _png(data, xmp):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    payload = b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + xmp
    chunk = struct.pack(">I", len(payload)) + b"iTXt" + payload + struct.pack(">I", zlib.crc32(b"iTXt" + payload))
    out, i = bytearray(data[:8]), 8
    while i < len(data):
        length = struct.unpack(">I", data[i:i + 4])[0]
        kind = data[i + 4:i + 8]
        whole = data[i:i + 12 + length]
        if kind == b"iTXt" and data[i + 8:i + 8 + 18] == b"XML:com.adobe.xmp\x00":
            pass
        else:
            if kind == b"IDAT" and chunk:
                out += chunk
                chunk = b""
            out += whole
        i += 12 + length
    return bytes(out)


def _webp(data, xmp, size):
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("not a WebP")
    chunks, i = [], 12
    while i < len(data):
        kind, length = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
        chunks.append([kind, data[i + 8:i + 8 + length]])
        i += 8 + length + (length & 1)
    chunks = [c for c in chunks if c[0] != b"XMP "]
    if chunks[0][0] != b"VP8X":
        width, height = size
        flags = 0x10 if any(c[0] == b"ALPH" for c in chunks) or chunks[0][0] == b"VP8L" and _vp8l_alpha(chunks[0][1]) else 0
        vp8x = bytes([flags, 0, 0, 0]) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
        chunks.insert(0, [b"VP8X", vp8x])
    head = bytearray(chunks[0][1])
    head[0] |= 0x04  # XMP present
    chunks[0][1] = bytes(head)
    chunks.append([b"XMP ", xmp])
    body = b"".join(k + struct.pack("<I", len(v)) + v + (b"\x00" if len(v) & 1 else b"") for k, v in chunks)
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + body


def _vp8l_alpha(payload):
    return bool((payload[4] >> 4) & 1) if len(payload) > 4 else False


def _gif(data, xmp, comment):
    if data[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError("not a GIF")
    flags = data[10]
    i = 13 + (3 * 2 ** ((flags & 7) + 1) if flags & 0x80 else 0)
    # Drop any existing XMP application block and coadd comment right after the screen descriptor.
    while data[i:i + 2] == b"\x21\xff" and data[i + 3:i + 14] == b"XMP DataXMP" or data[i:i + 2] == b"\x21\xfe":
        j = i + (14 if data[i + 1] == 0xFF else 2)
        while data[j]:
            j += data[j] + 1
        i = j + 1
    magic = b"\x01" + bytes(range(255, -1, -1)) + b"\x00"
    application = b"\x21\xff\x0bXMP DataXMP" + xmp + magic
    note = comment.encode("utf-8")[:255 * 20]
    comment_block = b"\x21\xfe" + b"".join(bytes([len(note[k:k + 255])]) + note[k:k + 255] for k in range(0, len(note), 255)) + b"\x00"
    head = data[:13 + (3 * 2 ** ((flags & 7) + 1) if flags & 0x80 else 0)]
    return b"GIF89a" + head[6:] + application + comment_block + data[i:]


def stamp(path, fields, comment=""):
    """Write the XMP packet built from fields into path, in place."""
    path = Path(path)
    data = path.read_bytes()
    xmp = packet(**fields)
    suffix = path.suffix.lower()
    if suffix in (".jpg", ".jpeg"):
        data = _jpeg(data, xmp)
    elif suffix == ".png":
        data = _png(data, xmp)
    elif suffix == ".webp":
        from PIL import Image
        with Image.open(path) as image:
            size = image.size
        data = _webp(data, xmp, size)
    elif suffix == ".gif":
        data = _gif(data, xmp, comment or fields.get("rights", ""))
    else:
        raise ValueError(f"unsupported image type: {path.name}")
    path.write_bytes(data)


def read(path):
    """Return the XMP packet embedded in path as text, or ''."""
    data = Path(path).read_bytes()
    start = data.find(b"<x:xmpmeta")
    end = data.find(b"</x:xmpmeta>", start)
    return data[start:end + 12].decode("utf-8") if start >= 0 and end >= 0 else ""
