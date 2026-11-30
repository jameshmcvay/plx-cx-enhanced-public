#!/usr/bin/env python3
"""Package the standalone private app and companion payload; never installs them."""
import argparse
import gzip
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import sys
import tarfile

BASE=Path(__file__).resolve().parent
REPO=BASE.parents[1]
sys.path.insert(0,str(REPO/'ci'))
from mkipk import write_ar, EPOCH

APP='nz.jhm.tvenhancements'
MODULES=('coordinator.py','store.py','runtime.py','workers.py','transport.py','daemon.py','install.py','native_roles.py')
EXTRAS=('start.sh','privacy.py')


def archive(files):
    raw=io.BytesIO()
    with tarfile.open(fileobj=raw,mode='w',format=tarfile.GNU_FORMAT) as tar:
        for name,(payload,mode) in sorted(files.items()):
            info=tarfile.TarInfo(name)
            info.mode,info.size,info.mtime=mode,len(payload),EPOCH
            info.uid=info.gid=0; info.uname=info.gname='root'
            tar.addfile(info,io.BytesIO(payload))
    return gzip.compress(raw.getvalue(),mtime=0)


def encoded(value):
    return (json.dumps(value,indent=2,sort_keys=True)+'\n').encode()


def build(bridge,output):
    binary=Path(bridge).read_bytes()
    if (binary[:7]!=b'\x7fELF\x01\x01\x01' or len(binary)<52 or
            struct.unpack_from('<H',binary,18)[0]!=40):
        raise ValueError('expected 32-bit ARM little-endian bridge')
    app=json.loads((BASE/'app/appinfo.json').read_text())
    if app['id']!=APP or app['type']!='web': raise ValueError('unexpected app identity')
    files={}
    for name in ('appinfo.json','index.html','app.css','app.js','model.js','icon.png'):
        files['usr/palm/applications/'+APP+'/'+name]=((BASE/'app'/name).read_bytes(),0o644)
    files['usr/palm/applications/'+APP+'/theme.css']=((BASE/'theme.css').read_bytes(),0o644)
    service=APP+'.service'
    files['usr/palm/services/'+service+'/bridge']=(binary,0o755)
    files['usr/palm/services/'+service+'/services.json']=(encoded(dict(id=service,
        description='TV Enhancements bridge',engine='native',executable='bridge',
        services=[dict(name=service,commands=[])])),0o644)
    files['usr/palm/packages/'+APP+'/packageinfo.json']=(encoded(dict(id=APP,app=APP,
        services=[service],requiredPermissions=[],package_format_version=2,loc_name=app['title'],
        vendor=app['vendor'],version=app['version'])),0o644)
    size=(sum(len(value[0]) for value in files.values())+1023)//1024
    control=('Package: '+APP+'\nVersion: '+app['version']+'\nArchitecture: arm\n'
        'Maintainer: James McVay\nDescription: Personal CX enhancement controls\n'
        'Installed-Size: '+str(size)+'\nwebOS-Package-Format-Version: 2\n'
        'webOS-Packager-Version: plx-enhancements-package.py\n').encode()
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    ipk=output/(APP+'_'+app['version']+'_arm.ipk')
    write_ar(ipk,[('debian-binary',b'2.0\n'),('control.tar.gz',archive({'control':(control,0o644)})),
                  ('data.tar.gz',archive(files))])
    companion={name:((BASE/name).read_bytes(),0o600) for name in MODULES}
    companion['start.sh']=((BASE/'start.sh').read_bytes(),0o700)
    companion['privacy.py']=((REPO/'tools/tv-privacy-helper.py').read_bytes(),0o600)
    companion['bridge']=(binary,0o555)
    companion['manifest.sha256']=(''.join(hashlib.sha256(data).hexdigest()+'  '+name+'\n'
        for name,(data,_) in sorted(companion.items())).encode(),0o600)
    bundle=output/'tv-enhancements-companion.tar.gz'
    bundle.write_bytes(archive(companion))
    return ipk,bundle


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bridge',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    for result in build(args.bridge,args.output):
        print(result.name+' sha256='+hashlib.sha256(result.read_bytes()).hexdigest())
