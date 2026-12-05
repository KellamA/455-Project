#!/usr/bin/env python3
"""Strip payloads from a pcap so only protocol headers remain.

Usage: sanitize_pcap.py IN.pcap OUT.pcap

Each packet is cut right after its Ethernet + IP + TCP/UDP/ICMP headers. The
original on-the-wire length is kept in the record header, so packet sizes and
timing are still correct, but no application data (TLS records, SSH packets,
syslog text) is saved. Only classic little/big-endian pcap with Ethernet
link type is supported, which is what tcpdump -w produces on these interfaces.
"""

import struct
import sys

ETH_HDR = 14
LINKTYPE_ETHERNET = 1


def header_len(pkt: bytes) -> int:
    off = ETH_HDR
    if len(pkt) < off:
        return len(pkt)
    ethertype = struct.unpack("!H", pkt[12:14])[0]
    while ethertype in (0x8100, 0x88A8) and len(pkt) >= off + 4:  # VLAN tags
        ethertype = struct.unpack("!H", pkt[off + 2:off + 4])[0]
        off += 4
    if ethertype == 0x0806:
        if len(pkt) < off + 8:
            return min(len(pkt), off)
        return min(len(pkt), off + 8 + 2 * (pkt[off + 4] + pkt[off + 5]))
    if ethertype != 0x0800 or len(pkt) < off + 20:
        return min(len(pkt), off)
    ihl = (pkt[off] & 0x0F) * 4
    if pkt[off] >> 4 != 4 or ihl < 20:
        return off
    if struct.unpack_from("!H", pkt, off + 6)[0] & 0x1fff:
        return min(len(pkt), off + ihl)
    proto = pkt[off + 9]
    off += ihl
    if proto == 6 and len(pkt) >= off + 13:     # TCP
        off += (pkt[off + 12] >> 4) * 4
    elif proto == 17:                            # UDP
        off += 8
    elif proto == 1:                             # ICMP: type/code/checksum/id/seq
        off += 8
    return min(len(pkt), off)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, "rb") as f:
        data = f.read()
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        e = "<"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        e = ">"
    else:
        raise SystemExit(f"{src}: not a classic pcap file")
    if len(data) < 24:
        raise SystemExit(f"{src}: incomplete pcap header")
    linktype = struct.unpack(e + "I", data[20:24])[0]
    if linktype != LINKTYPE_ETHERNET:
        raise SystemExit(f"{src}: link type {linktype} not supported (need Ethernet)")

    out = bytearray(data[:24])
    pos, n = 24, 0
    while pos + 16 <= len(data):
        ts_s, ts_u, incl, orig = struct.unpack(e + "IIII", data[pos:pos + 16])
        if pos + 16 + incl > len(data):
            raise SystemExit(f"{src}: incomplete packet")
        pkt = data[pos + 16:pos + 16 + incl]
        pos += 16 + incl
        keep = pkt[:header_len(pkt)]
        out += struct.pack(e + "IIII", ts_s, ts_u, len(keep), orig) + keep
        n += 1
    if pos != len(data):
        raise SystemExit(f"{src}: incomplete packet header")
    with open(dst, "xb") as f:
        f.write(out)
    print(f"{dst}: {n} packets, headers only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
