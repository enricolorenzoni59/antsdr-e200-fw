#!/usr/bin/env python3
"""bitinfo.py FILE.bit: print the Xilinx .bit header fields and the SHA256 of the configuration payload.

A .bit file is a header (design name, part, date, time) followed by the configuration data.
Two builds of the same design differ in the header; equal payloads mean the same configuration.
Prints JSON.
"""
import hashlib, json, struct, sys


def parse(data):
    # Fixed 13-byte preamble: length 9, 9 bytes of magic, length 1.
    if data[:2] != b'\x00\x09' or data[11:13] != b'\x00\x01':
        raise ValueError('not a .bit file')
    pos, fields = 13, {}
    names = {b'a': 'design', b'b': 'part', b'c': 'date', b'd': 'time'}
    while pos < len(data):
        key = data[pos:pos + 1]; pos += 1
        if key == b'e':
            (n,) = struct.unpack('>I', data[pos:pos + 4]); pos += 4
            payload = data[pos:pos + n]
            if len(payload) != n:
                raise ValueError('truncated payload')
            return fields, payload
        if key not in names:
            raise ValueError(f'unexpected field {key!r} at {pos - 1}')
        (n,) = struct.unpack('>H', data[pos:pos + 2]); pos += 2
        fields[names[key]] = data[pos:pos + n].rstrip(b'\0').decode('ascii', 'replace'); pos += n
    raise ValueError('no payload field')


if __name__ == '__main__':
    data = open(sys.argv[1], 'rb').read()
    fields, payload = parse(data)
    print(json.dumps(dict(fields, file_sha256=hashlib.sha256(data).hexdigest(), payload_bytes=len(payload),
                          payload_sha256=hashlib.sha256(payload).hexdigest()), indent=1))
