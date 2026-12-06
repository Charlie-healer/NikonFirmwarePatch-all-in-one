#!/usr/bin/env python3
"""Guard: SP AF intercept ids stay disjoint from the feature string ids.

The SP AF port intercepts the stock text resolver at a fixed set of message
ids: the core classifier tests the title and subtitle ids (z8spaf/src/
core.S) and the nine title-lookup trampolines test the title id again
(z8spaf/src/text.S).  The feature groups own string ids 3137 and up
through z8patch/shared.py STRING_IDS, and the extended shared tables emit
exactly those ids, so an intercept id inside a registered range silently
replaces feature text with SP text at runtime.

That collision was real: the SP page title rode 0xC41 (decimal 3137), the
first opengate-nraw string id, so a camera with sp-af showed the SP title
「活动拍摄对象侦测选项」 where the N-RAW 3:2 image-size page wanted its
first row「[FX] 8256×5504  30p」(found on a real camera on 2026-12-06).
The title moved to 0xCB3 (decimal 3251), past the highest registered id
3250, so both the six-group and the seven-group table shapes keep it free.
0xC40 (decimal 3136) stays: it is the last stock id, the empty string the
classifier hands out for the subtitle, and no feature group owns it.

The sweep parses the cmp/cmn immediate operands of core.S and text.S with
the comments stripped, so the disassembly listings in the header notes
cannot leak in as instructions.  Every immediate enters the set, not only
the SP message ids: any future comparison against a value in a registered
string range would hijack a lookup the same way, so the conservative set
is the invariant.  The inert data-tail words (the font index metadata
{0xC40, 0xC41, 0xC42} of core.S) are not intercepts, so they stay outside
the set; only a comparison can redirect a lookup.

Runs anywhere; needs no firmware, capstone or unicorn.  Run directly:
python -B tests/test_spaf_message_ids.py
"""
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from z8patch.shared import STRING_IDS  # noqa: E402

SRC = ROOT / 'z8spaf' / 'src'

# A 32-bit cmp/cmn with a 12-bit immediate: the only instruction shape the
# classifier and the trampolines can intercept a message id with.
_CMP_IMM = re.compile(r'\b(?:cmp|cmn)\s+w\d+,\s*#(0x[0-9a-fA-F]+|\d+)\b')


def _code_text(path):
    """One source file with /* */ and // comments removed.

    The header notes of the two units carry disassembly listings full of
    cmp lines, so the sweep must read instructions only.
    """
    text = path.read_text(encoding='utf-8')
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    text = re.sub(r'//[^\n]*', ' ', text)
    return text


def intercept_ids():
    """Every 12-bit immediate the two intercept units compare against."""
    ids = set()
    for name in ('core.S', 'text.S'):
        for value in _CMP_IMM.findall(_code_text(SRC / name)):
            ids.add(int(value, 16) if value[:2].lower() == '0x'
                    else int(value))
    return ids


def registered_string_ids():
    """Every id any registered feature group owns, with its owner."""
    used, owner = set(), {}
    for name, (first, count) in STRING_IDS.items():
        for ident in range(first, first + count):
            used.add(ident)
            owner.setdefault(ident, name)
    return used, owner


class SpafMessageIdTests(unittest.TestCase):

    def test_intercept_ids_stay_off_the_feature_string_ids(self):
        used, owner = registered_string_ids()
        spaf = intercept_ids()
        # Parser sanity, holding before and after the 0xC41 -> 0xCB3 move:
        # the sweep must find the classifier's subtitle compare 0xC40 (the
        # one SP id that never moves) and at least the two SP message ids
        # beside it, or an edit to the source style silenced the sweep.
        self.assertIn(0xC40, spaf,
                      'the sweep no longer finds the classifier compares; '
                      'check the regex against z8spaf/src/core.S')
        self.assertGreaterEqual(len(spaf), 3,
                                'the sweep found too few compares: %r'
                                % sorted(hex(i) for i in spaf))
        hits = sorted(spaf & used)
        self.assertFalse(
            hits,
            'SP AF intercept ids collide with feature string ids: '
            + ', '.join('%s (decimal %d, owned by %s)'
                        % (hex(i), i, owner[i]) for i in hits))


if __name__ == '__main__':
    unittest.main(verbosity=2)
