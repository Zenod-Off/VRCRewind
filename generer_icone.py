"""Générateur autonome (sans dépendance externe) d'une icône .ico multi-tailles pour VRCRewind."""

import math
import os
import struct
import zlib

DOSSIER_SCRIPT = os.path.dirname(os.path.abspath(__file__))
FICHIER_ICO = os.path.join(DOSSIER_SCRIPT, "vrcrewind.ico")
TAILLES_ICO = (16, 32, 48, 64, 128, 256)


def _sdf_rounded_box(px, py, bx, by, r):
    qx = abs(px) - bx + r
    qy = abs(py) - by + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def _point_dans_triangle(px, py, ax, ay, bx, by, cx, cy):
    d1 = (px - bx) * (ay - by) - (ax - bx) * (py - by)
    d2 = (px - cx) * (by - cy) - (bx - cx) * (py - cy)
    d3 = (px - ax) * (cy - ay) - (cx - ax) * (py - ay)
    has_neg = (d1 < 0.0) or (d2 < 0.0) or (d3 < 0.0)
    has_pos = (d1 > 0.0) or (d2 > 0.0) or (d3 > 0.0)
    return not (has_neg and has_pos)


def _sample_icone(nx, ny):
    """Échantillonne le motif VRCRewind (Monochrome Télémétrie) en coordonnées [-1, 1]."""
    d_box = _sdf_rounded_box(nx, ny, 0.88, 0.88, 0.28)
    if d_box > 0.0:
        return (0.0, 0.0, 0.0, 0.0)

    # Fond sombre mat avec très léger gradient vertical statique
    t = max(0.0, min(1.0, (ny + 0.88) / 1.76))
    r = 18.0 * (1.0 - t) + 11.0 * t
    g = 21.0 * (1.0 - t) + 13.0 * t
    b = 29.0 * (1.0 - t) + 18.0 * t

    # Bordure fine 1px télémétrie
    if d_box > -0.055:
        r, g, b = 46.0, 53.0, 70.0

    # Double chevron Rewind (<<) centré légèrement à droite pour l'équilibre optique
    tri_gauche = _point_dans_triangle(nx, ny, -0.52, 0.0, -0.02, -0.34, -0.02, 0.34)
    tri_droite = _point_dans_triangle(nx, ny, -0.02, 0.0, 0.48, -0.34, 0.48, 0.34)
    if tri_gauche:
        r, g, b = 122.0, 162.0, 247.0  # Unique accent bleu-acier (#7aa2f7)
    elif tri_droite:
        r, g, b = 243.0, 244.0, 246.0  # Monochrome clair (#f3f4f6)

    # Petit repère circulaire télémétrie en haut à droite
    if math.hypot(nx - 0.56, ny + 0.56) <= 0.085:
        r, g, b = 122.0, 162.0, 247.0

    return (r, g, b, 255.0)


def _encoder_png_rgba(largeur, hauteur, pixels_rgba):
    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    lignes = bytearray()
    stride = largeur * 4
    for y in range(hauteur):
        lignes.append(0)
        debut = y * stride
        lignes.extend(pixels_rgba[debut : debut + stride])

    ihdr = struct.pack(">IIBBBBB", largeur, hauteur, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(lignes), level=9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _encoder_dib_bgra(taille, pixels_rgba):
    """Encode une frame ICO Windows 32-bit BGRA DIB (BITMAPINFOHEADER + XOR + AND)."""
    xor_data = bytearray(taille * taille * 4)
    row_stride_and = ((taille + 31) // 32) * 4
    and_data = bytearray(row_stride_and * taille)

    dst = 0
    for y_out in range(taille):
        y_src = taille - 1 - y_out
        src_row = y_src * taille * 4
        and_row = y_out * row_stride_and
        for x in range(taille):
            p = src_row + x * 4
            r = pixels_rgba[p]
            g = pixels_rgba[p + 1]
            b = pixels_rgba[p + 2]
            a = pixels_rgba[p + 3]
            xor_data[dst] = b
            xor_data[dst + 1] = g
            xor_data[dst + 2] = r
            xor_data[dst + 3] = a
            dst += 4
            if a < 128:
                and_data[and_row + (x // 8)] |= 1 << (7 - (x % 8))

    header = struct.pack(
        "<IiiHHIIiiII",
        40,
        taille,
        taille * 2,
        1,
        32,
        0,
        len(xor_data) + len(and_data),
        0,
        0,
        0,
        0,
    )
    return header + bytes(xor_data) + bytes(and_data)


def rendre_pixels_rgba(taille, supersample=3):
    buf = bytearray(taille * taille * 4)
    inv_ss = 1.0 / supersample
    inv_cnt = 1.0 / (supersample * supersample)
    idx = 0
    for y in range(taille):
        for x in range(taille):
            sr = sg = sb = sa = 0.0
            for sy in range(supersample):
                ny = ((y + (sy + 0.5) * inv_ss) / taille) * 2.0 - 1.0
                for sx in range(supersample):
                    nx = ((x + (sx + 0.5) * inv_ss) / taille) * 2.0 - 1.0
                    cr, cg, cb, ca = _sample_icone(nx, ny)
                    w = ca / 255.0
                    sr += cr * w
                    sg += cg * w
                    sb += cb * w
                    sa += ca
            alpha = sa * inv_cnt
            if alpha > 0.5:
                inv_a = 255.0 / sa
                buf[idx] = max(0, min(255, int(round(sr * inv_a))))
                buf[idx + 1] = max(0, min(255, int(round(sg * inv_a))))
                buf[idx + 2] = max(0, min(255, int(round(sb * inv_a))))
                buf[idx + 3] = max(0, min(255, int(round(alpha))))
            idx += 4
    return bytes(buf)


def rendre_png_taille(taille, supersample=3):
    return _encoder_png_rgba(taille, taille, rendre_pixels_rgba(taille, supersample=supersample))


def generer_ico(chemin_sortie=FICHIER_ICO, tailles=TAILLES_ICO):
    images = []
    for t in tailles:
        rgba = rendre_pixels_rgba(t, supersample=3 if t <= 64 else 2)
        payload = _encoder_png_rgba(t, t, rgba) if t >= 256 else _encoder_dib_bgra(t, rgba)
        images.append((t, payload))

    entete = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    repertoire = bytearray()
    payloads = bytearray()

    for taille, img_bytes in images:
        dim = 0 if taille >= 256 else taille
        repertoire.extend(
            struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(img_bytes), offset)
        )
        payloads.extend(img_bytes)
        offset += len(img_bytes)

    with open(chemin_sortie, "wb") as f:
        f.write(entete)
        f.write(repertoire)
        f.write(payloads)

    return chemin_sortie


if __name__ == "__main__":
    sortie = generer_ico()
    print(f"Icône multi-tailles générée : {sortie} ({os.path.getsize(sortie)} octets)")
