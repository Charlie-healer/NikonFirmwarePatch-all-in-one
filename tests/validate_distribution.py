#!/usr/bin/env python3
"""Test pinned loaders and archive rejection; stock fixture stays outside the repository."""
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile,warnings,zipfile
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from z8patch.compiled import load
from tools.check_release import CODE_FILES,MANIFEST,MANIFEST_SCHEMA,check_release

def need(ok,message):
    if not ok:raise RuntimeError(message)
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--stock',type=Path);ap.add_argument('--archive',type=Path)
    ap.add_argument('--archive-only',action='store_true');ap.add_argument('--compiler',default='clang',
        help='compiler for the source-only checks (default: the clang on PATH)')
    ap.add_argument('--report',type=Path,required=True);a=ap.parse_args()
    need(not a.report.exists(),'Report exists');need(a.archive if a.archive_only else a.stock,'Provide stock or archive-only')
    rows=[];failures=[];deferred={}
    # A negative control passes only when the checker refuses, and with `message` when one is given.
    def reject(name,fn,message=None):
        try:fn()
        except (ValueError,KeyError,zipfile.BadZipFile) as e:
            need(message is None or message in str(e),'Rejected with another message: '+str(e))
            rows.append(dict(test=name,result='REJECTED',message=str(e)))
        else:raise RuntimeError('Accepted negative control: '+name)
    try:
      with tempfile.TemporaryDirectory(prefix='nikon-distribution-') as folder:
        temp=Path(folder)
        if not a.archive_only:
            # Clone source only into an isolated test tree, excluding all full firmware and runtimes.
            from tools.check_release import SOURCE_FILES
            isolated=temp/'toolkit'
            for n in SOURCE_FILES:
                target=isolated/n;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((ROOT/n).read_bytes())
            units=json.loads((ROOT/'resources/compiled.json').read_text())['units']
            with patch('z8patch.compiled.ROOT',isolated):
                for name,u in units.items():
                    path=isolated/u['resource']
                    reject(name+' missing asset, no fallback',lambda:load(name))
                    path.write_bytes(b'x');reject(name+' truncated asset',lambda:load(name))
                    raw=(ROOT/u['resource']).read_bytes();path.write_bytes(bytes([raw[0]^1])+raw[1:])
                    reject(name+' corrupt asset',lambda:load(name));path.unlink()
            out=temp/'missing-output'
            cmd=[sys.executable,'-B',str(isolated/'patch.py'),str(a.stock.resolve()),'--version','00.00','--tag','t0','--output',str(out)]
            result=subprocess.run(cmd,capture_output=True,text=True,env=dict(os.environ,PATH=''))
            need(result.returncode!=0 and 'Precompiled patch missing' in result.stderr and not out.exists(),'Missing prebuilt must stop CLI before output')
            rows.append(dict(test='missing asset CLI no compiler/no output',result='PASS'))
            # Compile from source without any prebuilt asset. Source equivalence is scoped per unit,
            # as in validate_combinations.py: a unit pinned with this compiler must reproduce, a unit
            # that reproduces under it verifies as well, and the rest defer with their pinned
            # compiler. load() compares the source fingerprint, the symbol table and the bytes.
            need(shutil.which(a.compiler),'Compiler not found: '+a.compiler+'. Pass --compiler or put clang on PATH')
            version=subprocess.check_output([a.compiler,'--version'],text=True).splitlines()[0]
            with patch('z8patch.compiled.ROOT',isolated):
                for name,unit in units.items():
                    try:code,_=load(name,'source',a.compiler)
                    except ValueError as e:
                        # Only the two code-generation verdicts defer. A source that does not match
                        # its fingerprint, or that fails to compile, is a defect under any compiler.
                        generation=str(e).startswith(('Compiled symbols differ: ','Patch code differs from the reviewed recipe: '))
                        need(generation and unit['compiler']!=version,str(e))
                        deferred[name]=unit['compiler']
                        rows.append(dict(test=name+' source checkout without assets',result='DEFERRED',pinned_compiler=unit['compiler']))
                        continue
                    need(code==(ROOT/unit['resource']).read_bytes(),'Source-only byte mismatch')
                    rows.append(dict(test=name+' source checkout without assets',result='PASS'))
        if a.archive:
            rows.append(dict(test='exact archive',**check_release(a.archive)))
            with zipfile.ZipFile(a.archive) as archive:members=[(e,archive.read(e)) for e in archive.infolist()]
            prefix=members[0][0].filename.split('/')[0];bad=temp/'bad.zip'
            def write(entries):
                with zipfile.ZipFile(bad,'w') as archive:
                    for e,raw in entries:archive.writestr(e,raw)
            # The extra firmware member carries the file type and the mode of a regular file, as
            # build_release.py writes every member. A plain name carries no file type, and then the
            # regular-member check of check_release refuses the archive before the allowlist does.
            # The control tests the allowlist, so it also asserts the message of the allowlist.
            extra=zipfile.ZipInfo(prefix+'/Z_8_0311.bin');extra.create_system=3;extra.external_attr=0o100644<<16
            write(members+[(extra,b'excluded')]);reject('extra firmware',lambda:check_release(bad),'Release member allowlist mismatch')
            write(members[:-1]);reject('missing member',lambda:check_release(bad))
            # zipfile warns as it writes the duplicated name. The duplicate is the point of this
            # control, so the warning is silenced for that one write and nothing else.
            with warnings.catch_warnings():
                warnings.filterwarnings('ignore',message='Duplicate name:',category=UserWarning)
                write(members+[members[0]])
            reject('duplicate member',lambda:check_release(bad))
            for code in CODE_FILES:
                altered=[(e,bytes([raw[0]^1])+raw[1:] if e.filename==prefix+'/'+code else raw) for e,raw in members]
                write(altered);reject('damaged '+code,lambda:check_release(bad))
                # A self-consistent archive manifest must not redefine reviewed machine code.
                def reseal(e,raw):
                    if e.filename==prefix+'/'+MANIFEST:
                        record=json.loads(raw)
                        newraw=next(r for i,r in altered if i.filename==prefix+'/'+code)
                        record['files'][code]['sha256']=hashlib.sha256(newraw).hexdigest()
                        return json.dumps(record).encode()
                    return raw
                write([(e,reseal(e,raw)) for e,raw in altered]);reject('resealed changed '+code,lambda:check_release(bad))
            # Every unit is pinned through the compiled_units table of the manifest, the shutter-sound
            # unit included. A swapped member stays rejected even when the manifest is resealed and its
            # units row describes the swapped bytes.
            shutter='resources/shuttersound.bin'
            def shutter_reseal(e,raw):
                if e.filename==prefix+'/'+shutter:return bytes([raw[0]^1])+raw[1:]
                if e.filename==prefix+'/'+MANIFEST:
                    record=json.loads(raw)
                    swapped=next(bytes([r[0]^1])+r[1:] for i,r in members if i.filename==prefix+'/'+shutter)
                    record['files'][shutter]={'bytes':len(swapped),'sha256':hashlib.sha256(swapped).hexdigest()}
                    record['compiled_units']['shuttersound']['sha256']=record['files'][shutter]['sha256']
                    return json.dumps(record).encode()
                return raw
            write([(e,shutter_reseal(e,raw)) for e,raw in members])
            reject('resealed shutter-sound unit against the units table',lambda:check_release(bad),'Compiler/source provenance mismatch')
            # check_release accepts schema 4 only. Each legacy record is rebuilt from the valid archive
            # in the shape of its schema and keeps the digests of that archive, so the refusal must come
            # from the schema check: the expected message names the schema of the record. check_release
            # reads the schema before the member allowlist. Schema 3 carried the shutter-sound unit
            # outside compiled_units, in a section of its own. Schema 2 had none.
            recipe=json.loads(next(raw for e,raw in members if e.filename==prefix+'/resources/shuttersound.json'))
            def legacy(schema):
                def edit(e,raw):
                    if e.filename!=prefix+'/'+MANIFEST:return raw
                    record=json.loads(raw);record['schema']=schema;record['compiled_units'].pop('shuttersound')
                    if schema==3:record['shuttersound_unit']={k:recipe[k] for k in ('bytes','sha256','filled_sha256','compiler')}
                    return json.dumps(record).encode()
                return edit
            for schema in (2,3):
                write([(e,legacy(schema)(e,raw)) for e,raw in members])
                reject('legacy schema %d manifest'%schema,lambda:check_release(bad),
                       'Release manifest schema %s is not supported. This checker accepts schema %s only'%(schema,MANIFEST_SCHEMA))
            reject('wrong source commit',lambda:check_release(a.archive,'0'*40))
    except Exception as e:
        failures.append(str(e));raise
    finally:
        a.report.parent.mkdir(parents=True,exist_ok=True)
        a.report.write_text(json.dumps(dict(status='FAIL' if failures else 'PASS',tests=rows,failures=failures,deferred_units=deferred,checker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()),indent=2)+'\n')
    print('PASS:',len(rows),'distribution checks')
    if deferred:print('DEFERRED:',len(deferred),'source checks on units pinned by another compiler:',', '.join(deferred))
if __name__=='__main__':main()
