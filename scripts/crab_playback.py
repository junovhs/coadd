"""Lossless, patch-compressed APNG and ten-frame ProRes for a moving camera."""

import struct
import subprocess as sp
import zlib

import cv2
import numpy as np


def chunk(f, tag, data):
    f.write(struct.pack(">I", len(data)))
    f.write(tag)
    f.write(data)
    f.write(struct.pack(">I", zlib.crc32(data, zlib.crc32(tag))))


def animated(out, field, cores):
    # Each PNG frame occupies exactly the variable rectangle after the first.
    with (out / "Crab_8000.apng").open("wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        chunk(f, b"IHDR", struct.pack(">IIBBBBB", 8000, 8000, 16, 2, 0, 0, 0))
        chunk(f, b"acTL", struct.pack(">II", 10, 0))
        seq = 0
        for i, core in enumerate(cores):
            a = core if i else field
            side = len(a)
            start = (8000 - side) // 2
            chunk(
                f,
                b"fcTL",
                struct.pack(">IIIIIHHBB", seq, side, side, start, start, 1, 4, 0, 0),
            )
            seq += 1
            ok, buf = cv2.imencode(
                ".png", a[:, :, ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 2]
            )
            if not ok:
                raise OSError("PNG encode failed")
            pos = 8
            while pos < len(buf):
                size, kind = struct.unpack_from(">I4s", buf, pos)
                if kind == b"IDAT":
                    data = buf[pos + 8 : pos + 8 + size].tobytes()
                    if i:
                        chunk(f, b"fdAT", struct.pack(">I", seq) + data)
                        seq += 1
                    else:
                        chunk(f, b"IDAT", data)
                pos += 12 + size
        chunk(f, b"IEND", b"")


def masters(out, field, cores):
    whole = np.rint(field * 65535).astype("uint16")
    crops = [np.rint(c * 257).astype("uint16") for c in cores]
    whole[3616:4384, 3616:4384] = crops[0]
    animated(out, whole, crops)
    print("APNG ready", flush=True)
    with sp.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-s",
            "8000x8000",
            "-pix_fmt",
            "rgb48le",
            "-r",
            "4",
            "-i",
            "-",
            "-vf",
            "scale=out_color_matrix=bt709",
            "-c:v",
            "prores_ks",
            "-profile:v",
            "3",
            "-pix_fmt",
            "yuv422p10le",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-threads",
            "6",
            out / "Crab_8000_4fps.mov",
        ],
        stdin=sp.PIPE,
    ) as p:
        for core in crops:
            whole[3616:4384, 3616:4384] = core
            p.stdin.write(memoryview(whole).cast("B"))
        p.stdin.close()
        if p.wait():
            raise RuntimeError("ProRes encode failed")
