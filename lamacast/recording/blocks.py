"""The gzip container of a .lcast file: independent blocks that carry their own size and time."""

import struct
import zlib
from dataclasses import dataclass

# 10-byte gzip header with FEXTRA set, then XLEN=12 and one "LC" field of 8 bytes.
GZIP_START = bytes([0x1F, 0x8B, 0x08, 0x04, 0, 0, 0, 0, 0, 0xFF])
EXTRA = struct.Struct("<H2sHII")  # XLEN, id, data length, block size, start time
PREFIX = len(GZIP_START) + EXTRA.size
TRAILER = struct.Struct("<II")  # CRC32 and length of the plain data
MIN_BLOCK = PREFIX + TRAILER.size
MAX_PLAIN = 16 * 1024 * 1024  # a block is about 50 KB; more is a bomb


class RecordingError(Exception):
    """The file is not a .lcast recording, or is damaged beyond reading."""


class RecordingVersionError(RecordingError):
    """The file was written by a newer Lamacast than this one."""


@dataclass(frozen=True, slots=True)
class BlockInfo:
    """Where a block lies in the file and when it starts."""

    offset: int
    size: int
    t: int


def pack_block(lines: list[str], t: int) -> bytes:
    """Compress JSON lines into one self-contained gzip member starting at time `t` (ms)."""
    plain = "".join(f"{line}\n" for line in lines).encode("utf-8")
    packer = zlib.compressobj(level=6, wbits=-zlib.MAX_WBITS)
    body = packer.compress(plain) + packer.flush()
    size = PREFIX + len(body) + TRAILER.size
    extra = EXTRA.pack(12, b"LC", 8, size, t)
    trailer = TRAILER.pack(zlib.crc32(plain), len(plain))
    return GZIP_START + extra + body + trailer


def parse_prefix(prefix: bytes, offset: int) -> BlockInfo | None:
    """Read the start of a block; None if it is not one of ours."""
    if len(prefix) < PREFIX or prefix[:4] != GZIP_START[:4]:
        return None
    xlen, field, length, size, t = EXTRA.unpack_from(prefix, len(GZIP_START))
    if (xlen, field, length) != (12, b"LC", 8):
        return None
    return BlockInfo(offset, size, t)


def unpack_block(block: bytes) -> list[str]:
    """The lines of a whole block, checked against its CRC and the size limit."""
    body = block[PREFIX : len(block) - TRAILER.size]
    crc, length = TRAILER.unpack_from(block, len(block) - TRAILER.size)
    unpacker = zlib.decompressobj(wbits=-zlib.MAX_WBITS)
    try:
        plain = unpacker.decompress(body, MAX_PLAIN + 1)
    except zlib.error:
        raise RecordingError("a block does not unpack") from None
    if len(plain) > MAX_PLAIN or unpacker.unconsumed_tail:
        raise RecordingError("a block is too large")
    if len(plain) != length or zlib.crc32(plain) != crc:
        raise RecordingError("a block is damaged")
    try:
        return plain.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        raise RecordingError("a block is not text") from None
