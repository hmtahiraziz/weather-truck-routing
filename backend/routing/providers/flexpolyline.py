"""Minimal decoder (and test encoder) for HERE's Flexible Polyline format.

Spec: https://github.com/heremaps/flexible-polyline
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
DECODE = {c: i for i, c in enumerate(ALPHABET)}
FORMAT_VERSION = 1


def _unsigned_varints(encoded: str) -> Iterator[int]:
    result = shift = 0
    for ch in encoded:
        value = DECODE[ch]
        result |= (value & 0x1F) << shift
        if value & 0x20:
            shift += 5
        else:
            yield result
            result = shift = 0
    if shift:
        raise ValueError("Truncated flexible polyline")


def _to_signed(value: int) -> int:
    return ~(value >> 1) if value & 1 else value >> 1


def decode(encoded: str) -> list[tuple[float, ...]]:
    """Decode to (lat, lng) or (lat, lng, z) tuples."""
    values = _unsigned_varints(encoded)
    if next(values) != FORMAT_VERSION:
        raise ValueError("Unsupported flexible polyline version")
    header = next(values)
    precision = header & 0x0F
    third_dim = (header >> 4) & 0x07
    third_precision = (header >> 7) & 0x0F
    f = 10.0**precision
    fz = 10.0**third_precision

    out: list[tuple[float, ...]] = []
    lat = lng = z = 0
    for raw in values:
        lat += _to_signed(raw)
        lng += _to_signed(next(values))
        if third_dim:
            z += _to_signed(next(values))
            out.append((lat / f, lng / f, z / fz))
        else:
            out.append((lat / f, lng / f))
    return out


def _encode_unsigned(value: int) -> str:
    chars = []
    while value > 0x1F:
        chars.append(ALPHABET[(value & 0x1F) | 0x20])
        value >>= 5
    chars.append(ALPHABET[value])
    return "".join(chars)


def _encode_signed(value: int) -> str:
    return _encode_unsigned(~(value << 1) if value < 0 else value << 1)


def encode(points: Sequence[tuple[float, float]], precision: int = 5) -> str:
    """2D encoder; used by tests and fixtures."""
    f = 10**precision
    out = [_encode_unsigned(FORMAT_VERSION), _encode_unsigned(precision)]
    plat = plng = 0
    for lat, lng in points:
        ilat, ilng = round(lat * f), round(lng * f)
        out.append(_encode_signed(ilat - plat))
        out.append(_encode_signed(ilng - plng))
        plat, plng = ilat, ilng
    return "".join(out)
