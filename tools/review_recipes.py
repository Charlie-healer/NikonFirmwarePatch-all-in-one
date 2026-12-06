#!/usr/bin/env python3
"""Generate the maintainer candidate recipe; independently validate before release.

The seven feature groups are one product with one sanctioned omission, so the catalog
holds the profile of the form this run freezes: the seven groups by default, or the
six-group generation mode with --without-video-orientation."""
import argparse
import re
import json
from pathlib import Path
import sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from z8prores.package import Package,require_official_input
from features import FEATURES,compose

def format_catalog(catalog):
    # Keep range records readable and wrap profile index lists in groups of 16.
    def wrap(match):
        numbers = re.findall(r'\d+',match[1])
        return '"patches": [\n'+',\n'.join('        '+', '.join(numbers[i:i+16])
                                          for i in range(0,len(numbers),16))+'\n      ]'
    return re.sub(r'"patches": \[([\s\d,]+)\]', wrap, json.dumps(catalog,indent=2))+'\n'


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--stock',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--without-video-orientation',action='store_true',
                    help='freeze the six-group generation mode: the seven groups minus video-orientation')
    a=ap.parse_args()
    raw=a.stock.read_bytes();require_official_input(raw);package=Package(raw)
    # The supported selections are the seven groups together or the six-group
    # generation mode without video-orientation (features.selected_features), so
    # the catalog is the edit list of the requested composition and the profile
    # indexes it.
    names=[f for f in FEATURES if f!='video-orientation'] if a.without_video_orientation else list(FEATURES)
    key='+'.join(names)
    _,_,rows=compose(package.eg,names,check_recipe=False)
    # The catalog id is the FEATURES-order on/off mask of the selection, as in
    # features.compatibility and tests/validate_combinations.profile_id.
    mask=''.join('1' if f in names else '0' for f in FEATURES)
    profiles={key:dict(id='z8-c311-groups-v2-'+mask,features=names,patches=list(range(len(rows))))}
    print(key,len(rows),flush=True)
    with a.output.open('x') as f:
        f.write(format_catalog(dict(schema=2,scope='Pinned feature-byte recipes; independent validation and camera coverage are documented separately.',profiles=profiles,patches=rows)))

if __name__=='__main__':main()
