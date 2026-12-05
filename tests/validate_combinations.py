#!/usr/bin/env python3
"""The seven-group all-on build and its negative controls, using an external stock fixture.

One build leg: the only supported selection, all seven groups, built in prebuilt mode and
verified by request and by detection, then the two CLIs.  Source equivalence stays scoped per
unit: a unit pinned with the local compiler must reproduce exactly, and the full source-mode
build runs only when no unit defers.  Four negative-control classes prove the all-on guard of
features.selected_features: a subset, the sixth group alone, the legacy group names and an
unknown name.  Module 2 stays at 81,807,711 bytes in every product.
"""
import argparse,binascii,json,os,re,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from features import FEATURES,build,compatibility,compose,selected_features
from z8patch.compiled import compile_unit, load
from z8patch.contract import verify_contract
from z8prores.package import Package,require_official_input,sha
from verify import verify_pair

MODULE_BYTES=81807711            # module 2 of the official package; no product grows it
PROFILE_ID='z8-c311-groups-v2-1111111'
LEGACY=('framing','video-quality','photo-tools')   # group names of the retired v0.4.x CLI
ONLY='+'.join(FEATURES)          # the guard ends both of its messages with this list
FULL='Only the full selection is supported: '+ONLY   # the guard's message for a known subset
DAMAGED=[('unrelated data',0x2400000),('pre-capture code',0x890010),('shared strings',0x8F0010),
         ('shared bank',0x820000),('D10 hook',0x62E150),('PS11 callback',0x4BF1670),
         ('shutter-sound unit',0x40981010-0x40160000),('shutter-sound sound rows',0x40986000-0x40160000),
         ('shutter-sound api hook',0x40E3133C-0x40160000),('shutter-sound sound page',0x4B13000+0xA028CB050-0xA02808000),
         ('shutter-sound BSS size',0x80E8),
         ('sp-af core unit',0x401A0000-0x40160000+0x10)]
# The custom-shutter-sound facts of z8patch.contract.verify_contract: (name, EG offset,
# replacement, the fact that must refuse it). The replacement is 'flip' for one changed
# byte, ('b' or 'bl', target VA) for a branch word at the site, ('^', mask) for the word at
# the site with the mask applied, a struct format with its value, or the bytes themselves.
CONTRACT_FACTS=[('unit byte',0x40981100-0x40160000,'flip','filled unit differs'),
                ('api hook back into the stock flow',0x40E3133C-0x40160000,('b',0x40E31340),'api hook branch into the cave'),
                ('label hook back into the stock flow',0x4032E130-0x40160000,('b',0x4032E134),'label hook branch into the cave'),
                ('outer type text call',0x405A5618-0x40160000,('bl',0x403F2920),'outer type text call into the cave'),
                ('submit event callback',0x43D9EE68-0x40160000,('<Q',0x405A5878),'type menu callback into the unit'),
                ('refresh callback',0x4BF8100,('<Q',0x405A57F4),'type menu callback into the unit'),
                ('classifier register field',0x403EE460-0x40160000,'flip','label classifier words change the immediate only'),
                ('classifier immediate',0x403EE460-0x40160000,('^',0x20),'label classifier words load the table window'),
                ('sound page row count',0x4BD6050,('<H',5),'sound page fields'),
                ('sound page list rectangle',0x4BD6058,('<H',0x1E0),'sound page fields'),
                ('sound rows table',0x40986000-0x40160000,bytes(4),'sound rows keep the five stock rows'),
                ('picker row item',0x40986000-0x40160000+244,('<I',0x7E21),'picker row clones the fifth row'),
                ('event bindings table',0x40987000-0x40160000,bytes(8),'event bindings clone'),
                ('label classifier table',0x40988000-0x40160000,bytes(4),'label classifier clones'),
                ('cave gap after the unit',0x40985920-0x40160000,b'\x01','cave gaps stay stock zero'),
                ('BSS size word',0x80E8,('<Q',0x208E000),'private BSS size word')]

def need(ok,message):
    if not ok:raise RuntimeError(message)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--stock',type=Path,required=True)
    ap.add_argument('--report',type=Path,required=True)
    ap.add_argument('--compiler',default='clang',help='compiler for the source-equivalence checks (default: the clang on PATH)')
    a=ap.parse_args()
    need(not a.report.exists(),'Report exists')
    need(shutil.which(a.compiler),'Compiler not found: '+a.compiler+'. Pass --compiler or put clang on PATH')
    need(len(FEATURES)==7 and FEATURES[-1]=='sp-af','Seven feature groups with sp-af last')
    original=a.stock.read_bytes();require_official_input(original);pkg=Package(original)
    all_features=list(FEATURES)
    rows=[];failures=[]
    def reject(name,fn,message=None):
        try:fn()
        except (ValueError,KeyError) as exc:
            need(message is None or message in str(exc),'Rejected with another message: '+str(exc))
            rows.append(dict(test=name,result='REJECTED',message=str(exc)))
        else:raise RuntimeError('Accepted negative control: '+name)
    try:
        # The one build leg: the seven groups, prebuilt mode, then verification by request and by detection.
        eg,meta=build(pkg.eg,'00.00','t0',all_features)
        need(len(eg)==MODULE_BYTES,'Module 2 is not at its stock length')
        need(meta['features']==all_features and meta['profiles']=={'composition':PROFILE_ID},'Selection or profile mismatch')
        packet,checked=pkg.replace_eg(eg,'eg2070_0000t0.bi')
        need(len(packet)==len(original) and len(checked.eg)==MODULE_BYTES,'Container or module length changed')
        verified=verify_pair(original,packet,all_features,expected_version='00.00',expected_tag='t0')
        auto=verify_pair(original,packet)
        need(verified['status']=='PASS' and verified['features']==sorted(all_features) and verified['requested_features_checked'],
             'Requested verification')
        need(auto['status']=='PASS' and auto['features']==sorted(all_features) and not auto['requested_features_checked'],
             'Automatic detection')
        rows.append(dict(test='+'.join(all_features),result='PASS',profile=PROFILE_ID,edits=len(meta['edits']),
                         module_bytes=len(eg),payload_sha256=sha(eg),package_sha256=sha(packet)))
        print('+'.join(all_features)+': PASS',flush=True)
        # Negative-control class 1: every proper subset, through the guard and through each caller.
        # The guard answers a known subset with its full-selection message, and the control
        # requires that message in full: the unknown-name message ends with the same ONLY list,
        # so ONLY alone cannot tell a subset rejection from an unknown-name rejection.
        for mask in range(1,(1<<len(FEATURES))-1):
            names=[f for i,f in enumerate(FEATURES) if mask>>i&1]
            reject('subset '+'+'.join(names),lambda n=names:selected_features(n),FULL)
        for caller,fn in (('compose',lambda n:compose(pkg.eg,n)),
                          ('build',lambda n:build(pkg.eg,'00.00','t0',n)),
                          ('compatibility',lambda n:compatibility(pkg.eg,n))):
            reject('subset video-recording through '+caller,lambda:fn(['video-recording']),FULL)
        reject('subset feature claim',lambda:verify_pair(original,packet,['video-recording']))
        # Negative-control class 2: the sixth group alone. It is a known subset, so the guard
        # answers with the full-selection message, as in class 1.
        reject('custom-shutter-sound alone through compose',lambda:compose(pkg.eg,['custom-shutter-sound']),FULL)
        reject('custom-shutter-sound feature claim',lambda:verify_pair(original,packet,['custom-shutter-sound']))
        # Negative-control class 3: the legacy group names, rotated. The guard
        # names each one as unknown. The subset message ends with the same ONLY
        # list, so the legacy-name controls require the unknown-name text, and
        # the subset controls of classes 1 and 2 require the full-selection text.
        for stale in LEGACY:
            unknown='Unknown feature group: '+repr(stale)
            reject('legacy group name '+stale,lambda s=stale:selected_features([s]),unknown)
            reject('legacy group name '+stale+' through compatibility',lambda s=stale:compatibility(pkg.eg,[s]),unknown)
        # Negative-control class 4: an unknown name. It requires the unknown-name
        # message of the guard, for the reason of class 3.
        reject('unknown selection not-a-feature',lambda:selected_features(['not-a-feature']),
               'Unknown feature group: '+repr('not-a-feature'))
        reject('empty selection',lambda:selected_features([]))
        reject('duplicate selection',lambda:selected_features(['raw-precapture','raw-precapture']))
        reject('patched input',lambda:compatibility(eg,all_features))
        reject('wrong version',lambda:verify_pair(original,packet,all_features,expected_version='00.01',expected_tag='t0'))
        reject('wrong tag',lambda:verify_pair(original,packet,all_features,expected_version='00.00',expected_tag='t1'))
        reject('tag without version',lambda:verify_pair(original,packet,all_features,expected_tag='t0'))
        for name,at in DAMAGED:
            bad=bytearray(eg);bad[at]^=1;bad[-2:]=binascii.crc_hqx(bad[:-2],0).to_bytes(2,'big')
            damaged,_=pkg.replace_eg(bytes(bad),'eg2070_0000t0.bi')
            reject('valid checksums with '+name+' changed',lambda:verify_pair(original,damaged,all_features))
            reject('valid checksums with '+name+' changed, by detection',lambda:verify_pair(original,damaged))
        # The custom-shutter-sound facts of the composition contract: an image doctored at
        # one fact must fail that fact when it goes straight to verify_contract.
        def replacement(at,value):
            if value=='flip':return bytes([eg[at]^1])
            if isinstance(value,tuple) and value[0]=='^':
                return struct.pack('<I',struct.unpack_from('<I',eg,at)[0]^value[1])
            if isinstance(value,tuple) and value[0] in ('b','bl'):
                site,target=value
                return struct.pack('<I',(0x94000000 if site=='bl' else 0x14000000)|(((target-at-0x40160000)//4)&0x3FFFFFF))
            return struct.pack(*value) if isinstance(value,tuple) else bytes(value)
        need(verify_contract(pkg.eg,eg,all_features)['status']=='PASS','Composition contract')
        for name,at,value,fact in CONTRACT_FACTS:
            data=replacement(at,value)
            bad=bytearray(eg);bad[at:at+len(data)]=data
            reject('composition contract: '+name,lambda:verify_contract(pkg.eg,bytes(bad),all_features),fact)
        with tempfile.TemporaryDirectory(prefix='nikon-combinations-') as folder:
            temp=Path(folder);out=temp/'cli';env=dict(os.environ,PATH='')
            python=[sys.executable,'-B',str(ROOT/'patch.py'),str(a.stock.resolve())]
            # The CLI takes no selection: its one product is the seven groups.
            cmd=python+['--version','00.00','--tag','t0','--output',str(out)]
            r=subprocess.run(cmd,capture_output=True,text=True,env=env)
            need(r.returncode==0,r.stderr)
            got=(out/'Z_8_0000.bin').read_bytes();need(got==packet,'CLI output differs')
            need(len(Package(got).eg)==MODULE_BYTES,'CLI module 2 is not at its stock length')
            need({p.name for p in out.iterdir()}=={'Z_8_0000.bin','manifest.json','SHA256SUMS.txt'},'Unexpected CLI output')
            manifest=json.loads((out/'manifest.json').read_text())
            need(manifest['features']==all_features and manifest['profiles']=={'composition':PROFILE_ID},'CLI manifest selection')
            need(not manifest['capture_control']['diagnostic_footer'] and not manifest['capture_control']['configuration_required'],'Public capture options')
            r=subprocess.run(cmd,capture_output=True,text=True)
            need(r.returncode!=0 and (out/'Z_8_0000.bin').read_bytes()==got,'Existing output overwritten')
            rows.append(dict(test='CLI prebuilt with empty PATH; readback; exclusive output',result='PASS'))
            # The CLI has no --features: argparse refuses a subset before anything is read or
            # written, and the help names the only supported selection.
            subset=temp/'subset'
            r=subprocess.run(python+['--features','video-recording','--version','00.00','--tag','t0','--output',str(subset)],
                             capture_output=True,text=True,env=env)
            need(r.returncode!=0 and not subset.exists() and 'unrecognized arguments: --features video-recording' in r.stderr,
                 'CLI still takes --features or wrote output for a subset')
            r=subprocess.run(python+['--help'],capture_output=True,text=True,env=env)
            # argparse wraps the epilog to the width of the COLUMNS variable, and a narrow
            # width breaks a group name at one of its hyphens. Rejoin those names first.
            listed=re.sub(r'-\n\s*','-',r.stdout)
            need(r.returncode==0 and all(f in listed for f in all_features),'CLI help does not name the seven groups')
            rows.append(dict(test='CLI refuses --features; its help names the only supported selection',result='PASS'))
            # verify.py on the command line detects the groups; --features is gone.
            verify=[sys.executable,'-B',str(ROOT/'verify.py'),str(a.stock.resolve()),str(out/'Z_8_0000.bin')]
            r=subprocess.run(verify+['--version','00.00','--tag','t0'],capture_output=True,text=True,env=env)
            need(r.returncode==0,r.stderr)
            detected=json.loads(r.stdout)
            need(detected['status']=='PASS' and detected['features']==sorted(all_features) and not detected['requested_features_checked'],
                 'verify.py detection')
            r=subprocess.run(verify+['--features',*FEATURES],capture_output=True,text=True,env=env)
            need(r.returncode!=0 and 'unrecognized arguments: --features' in r.stderr,'verify.py still takes --features')
            rows.append(dict(test='verify.py CLI detects the seven groups; --features is gone',result='PASS'))
            invalid=temp/'wrong.bin';invalid.write_bytes(original[:-1]+bytes([original[-1]^1]))
            # A valid identity and no selection option leave the input gate as the only reason to
            # fail. The message names that gate, so an argparse exit cannot pass this control.
            r=subprocess.run([sys.executable,'-O',str(ROOT/'patch.py'),str(invalid),'--version','00.00',
                              '--tag','t0','--output',str(temp/'rejected')],capture_output=True,text=True)
            need(r.returncode!=0 and not (temp/'rejected').exists()
                 and 'Input must match the official Nikon Z8 C 3.11 SHA-256' in r.stderr,'Optimized Python skipped input guard')
            rows.append(dict(test='input guard under python -O; no output',result='PASS'))
        # Source equivalence is scoped per unit: this fork ships reviewed upstream bytes for units
        # the local toolchain cannot reproduce. Units pinned with the local compiler must reproduce
        # exactly; byte-identical others verify; the rest defer with their pinned compiler. The full
        # source-mode build of the seven groups runs only when nothing defers.
        units=json.loads((ROOT/'resources/compiled.json').read_text())['units']
        version=subprocess.check_output([a.compiler,'--version'],text=True).splitlines()[0]
        verified={};deferred={}
        for name,pin in units.items():
            pinned=pin['compiler']==version
            try:code,detail=compile_unit(name,a.compiler)
            except (OSError,ValueError,subprocess.SubprocessError):same=False;need(not pinned,'Source compile failed: '+name)
            else:same=detail['sha256']==pin['sha256'] and detail['bytes']==pin['bytes']
            need(same or not pinned,'Source/prebuilt mismatch: '+name)
            if same:
                # load() is the compose path in source mode: it compiles again and
                # compares the symbol table as well as the bytes.
                need(load(name,'source',a.compiler)[0]==code,'Source symbols differ: '+name)
                verified[name]=detail['sha256']
            else:deferred[name]=pin['compiler']
        rows.append(dict(test='source/prebuilt equivalence scoped to locally reproducible units',result='PASS',verified_units=verified,deferred_units=deferred))
        if not deferred:
            source,source_meta=build(pkg.eg,'00.00','t0',all_features,a.compiler,'source')
            need(len(source)==MODULE_BYTES and source==eg,'Source/prebuilt mismatch')
            rows.append(dict(test='all features source/prebuilt equivalence',result='PASS',payload_sha256=sha(source)))
    except Exception as exc:
        failures.append(str(exc));raise
    finally:
        a.report.write_text(json.dumps(dict(status='FAIL' if failures else 'PASS',scope='One seven-group offline build with envelope checks and explicit negative controls; no camera or CPU execution',tests=rows,failures=failures,checker_sha256=sha(Path(__file__).read_bytes()),input_sha256=sha(original)),indent=2)+'\n')

if __name__=='__main__':main()
