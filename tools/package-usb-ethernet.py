#!/usr/bin/env python3
"""Build a deterministic, explicit-file CX root companion bundle; never contacts a TV."""
import gzip,hashlib,io,pathlib,tarfile,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def build(output):
    paths={'helper.py':'tools/tv-usb-ethernet-helper.py','start.sh':'tools/usb-ethernet/start.sh','install.py':'tools/usb-ethernet/install.py','README.txt':'tools/tv-usb-ethernet-README.txt','LICENSE':'LICENSE'}
    files={name:(ROOT/path).read_bytes() for name,path in paths.items()}
    files['manifest.sha256']=''.join(hashlib.sha256(data).hexdigest()+'  '+name+'\n' for name,data in sorted(files.items())).encode()
    with open(output,'xb') as target,gzip.GzipFile(filename='',mode='wb',fileobj=target,mtime=0) as zipped,tarfile.open(fileobj=zipped,mode='w') as archive:
        for name,data in sorted(files.items()):
            info=tarfile.TarInfo('plx-usb-ethernet/'+name);info.size=len(data);info.mode=0o700 if name=='start.sh' else 0o600
            archive.addfile(info,io.BytesIO(data))
    print('Bundle SHA256: '+hashlib.sha256(pathlib.Path(output).read_bytes()).hexdigest())
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('usage: package-usb-ethernet.py OUTPUT.tar.gz')
    build(sys.argv[1])
