"""Rebuild only the FrontEnd delta in PartyPatch.cs.

Development only. Set FOC_COOKED to your local Steam 12831 CookedPC directory.
The generator reads the original UI_FrontEnd_m.xxx (or .foc-preview02.original)
and the 0.4.0 UI_FrontEnd_m.xxx.foc-preview03.previous.084d889c25b0 backup used
by native_panel.py. Neither input is included in the repository. No setup066
files are needed. End users and CI use PartyPatch.cs directly.
"""

import argparse
import base64
from pathlib import Path
import re
import zlib

from foc_panel import BASE, FRONT, ORIGINAL, digest, require, u, unpack, w


def number(n):
    """Unsigned 7-bit integers, as read by PartyPatch.Number."""
    data = bytearray()
    while n >= 128:
        data.append(128 | (n & 127))
        n >>= 7
    data.append(n)
    return data


def delta(source, target):
    # Encode unchanged runs by reference to the original SWF. Offsets are
    # relative to the end of the last run; low bit distinguishes literals.
    width = 12
    locations = {source[i:i + width]: i for i in range(len(source) - width + 1)}
    pos = start = last = 0
    edits = bytearray()
    while pos < len(target):
        offset = locations.get(target[pos:pos + width])
        if offset is None:
            pos += 1
            continue
        n = width
        while pos+n < len(target) and offset+n < len(source) and target[pos+n] == source[offset+n]:
            n += 1
        if pos > start:
            edits.extend(number(2 * (pos-start) + 1))
            edits.extend(target[start:pos])
        distance = offset-last
        edits.extend(number(n * 2))
        edits.extend(number((distance << 1) ^ (distance >> 31)))
        last = offset + n
        pos += n
        start = pos
    if start < len(target):
        edits.extend(number(2 * (len(target)-start) + 1))
        edits.extend(target[start:])
    compressed = zlib.compress(edits, 9)[2:-4]
    return base64.b64encode(compressed).decode('ascii')


def generate(new, template):
    backup = BASE / (FRONT + '.foc-preview02.original')
    raw = (backup if backup.is_file() else BASE / FRONT).read_bytes()
    require(digest(raw) == ORIGINAL, 'Expected original Steam 12831 FrontEnd package')
    require(len(new) == u(new, 4), 'FrontEnd movie length')
    data = unpack(raw)
    entry = 53497
    size, offset = u(data, entry), u(data, entry + 4)
    require((size, offset) == (390472, 5543301-228), 'FrontEnd export')
    obj = data[offset:offset+size]
    require(u(obj, 224) == 389492, 'FrontEnd movie extent')
    encoded = delta(bytes(obj[228:389720]), bytes(new))
    require(len(encoded) < 64000, 'Unexpected delta size, check source movie')
    data[entry:entry+8] = w(len(new)+980) + w(len(data))
    data.extend(obj[:216] + w(len(new)+4) + obj[220:224] + w(len(new)) + new + obj[389720:])
    for symbol, value in [('FrontLength', str(len(new))),
                          ('FrontMovie', '"' + digest(new) + '"'),
                          ('FrontPackage', '"' + digest(data) + '"'),
                          ('MainDiff', '"' + encoded + '"')]:
        template, matches = re.subn(r'(?m)(^ const (?:int|string) ' + symbol + r'=)[^;]+;',
                                     lambda match: match[1] + value + ';', template)
        require(matches == 1, 'Expected one declaration of ' + symbol)
    return template


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Fail if the checked-in patch is stale')
    args = parser.parse_args()
    from native_panel import local_movie, make
    new = make(local_movie())
    path = Path(__file__).with_name('PartyPatch.cs')
    previous = path.read_text(encoding='utf8')
    result = generate(new, previous)
    if args.check:
        require(previous == result, 'Regenerate PartyPatch.cs with python dev/make_patch.py')
    elif previous != result:
        path.write_text(result, encoding='utf8')
    print('FrontEnd movie', len(new), digest(new))
