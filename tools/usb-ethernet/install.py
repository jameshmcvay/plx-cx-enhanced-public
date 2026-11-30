#!/usr/bin/env python
"""Root-only, reversible CX companion installation. Python 2.7 / 3."""
from __future__ import print_function
import errno,fcntl,hashlib,json,os,shutil,signal,socket,stat,subprocess,sys,time
DEST='/var/lib/plx-usb-ethernet'
RUNTIME='/tmp/plx-usb-ethernet'
STARTUP='/var/lib/webosbrew/startup.sh'
REVIEWED='2c959534870d77c80ba7ae579fb1192d818cb5cec6a2a1bc4e016f408cffa6f8'
FILES=('helper.py','start.sh','install.py','README.txt','LICENSE')
HOOK='[ ! -x /var/lib/plx-usb-ethernet/start.sh ] || (/bin/sh /var/lib/plx-usb-ethernet/start.sh || :) </dev/null >>/tmp/plx-usb-ethernet-boot.log 2>&1 9>&- &'

def digest(data): return hashlib.sha256(data).hexdigest()
def read(path):
    with open(path,'rb') as source: return source.read()
def safe(path, directory=False):
    s=os.lstat(path)
    if s.st_uid != 0 or s.st_mode & 0o022 or stat.S_ISLNK(s.st_mode): raise RuntimeError('unsafe ownership: '+path)
    if directory and not stat.S_ISDIR(s.st_mode): raise RuntimeError('not a directory: '+path)
def atomic(path,data,mode=0o600):
    temp=path+'.new'
    fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    try:
        with os.fdopen(fd,'wb') as out: out.write(data);out.flush();os.fsync(out.fileno())
        os.rename(temp,path)
    finally:
        if os.path.exists(temp): os.unlink(temp)
def extend(original):
    if digest(original)!=REVIEWED: raise RuntimeError('SSH startup differs from the reviewed version; refusing to overwrite it')
    lines=original.decode('ascii').splitlines();out=[];count=0
    for line in lines:
        out.append(line)
        if line.strip()=='touch /tmp/webosbrew_startup':
            out.append(line[:len(line)-len(line.lstrip())]+HOOK);count+=1
    if count!=2: raise RuntimeError('expected both verified SSH success paths')
    return ('\n'.join(out)+'\n').encode('ascii')
def verify_package(source):
    safe(source,True)
    entries={}
    for line in read(source+'/manifest.sha256').decode('ascii').splitlines():
        value,name=line.split('  ',1)
        if name not in FILES or name in entries or len(value)!=64: raise RuntimeError('invalid package manifest')
        safe(source+'/'+name)
        if digest(read(source+'/'+name))!=value: raise RuntimeError('package checksum mismatch: '+name)
        entries[name]=value
    if set(entries)!=set(FILES): raise RuntimeError('incomplete package')
    return entries

def rpc(action):
    s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);s.settimeout(90)
    try:
        s.connect(RUNTIME+'/control.sock');s.sendall((action+'\n').encode('ascii'));data=b''
        while b'\n' not in data and len(data)<1024:
            chunk=s.recv(1024-len(data))
            if not chunk: break
            data+=chunk
        result=json.loads(data.decode('ascii'))
        if result.get('version')!=1 or result.get('scope')!='boot': raise RuntimeError('unexpected helper receipt')
        return result
    finally:s.close()

def stop():
    if os.path.exists(RUNTIME+'/state.json'):
        result=rpc('restore')
        if result.get('state')!='restored' or os.path.exists(RUNTIME+'/state.json'):
            raise RuntimeError('restore networking in Plx before uninstalling')
    try:pid=int(read(RUNTIME+'/pid').strip())
    except IOError:return
    try:args=read('/proc/%d/cmdline'%pid).split(b'\0')
    except IOError:return
    expected=[(DEST+'/helper.py').encode('ascii'),(RUNTIME+'/helper.py').encode('ascii')]
    if len(args)<2 or args[1] not in expected: raise RuntimeError('helper PID belongs to another process')
    os.kill(pid,signal.SIGTERM)
    for unused in range(30):
        if not os.path.exists('/proc/%d'%pid):return
        time.sleep(0.1)
    raise RuntimeError('helper did not stop')

def start():
    subprocess.check_call(['/bin/sh',DEST+'/start.sh'])
    for unused in range(30):
        try:
            result=rpc('status');print(json.dumps(result));return
        except (IOError,OSError,ValueError):time.sleep(0.2)
    raise RuntimeError('controller failed to start; inspect '+RUNTIME+'/controller.log')

def install(source):
    entries=verify_package(source)
    safe(os.path.dirname(DEST),True);safe(os.path.dirname(STARTUP),True);safe(STARTUP)
    if os.path.lexists(DEST):
        safe(DEST,True)
        receipt=json.loads(read(DEST+'/receipt.json').decode('ascii'))
        if digest(read(STARTUP))!=receipt['installed_sha']: raise RuntimeError('SSH startup changed after installation')
        if entries!=receipt['files']: raise RuntimeError('different version installed; uninstall it before upgrading')
        verify_package(DEST);start();return
    original=read(STARTUP);updated=extend(original)
    # Refuse to replace an active temporary experiment during installation.
    if os.path.exists(RUNTIME+'/state.json'):raise RuntimeError('restore the temporary workaround first')
    stop()
    os.mkdir(DEST,0o700)
    atomic(DEST+'/startup.before',original)
    receipt=dict(original_sha=digest(original),installed_sha=digest(updated),files=entries,startup_mode=stat.S_IMODE(os.stat(STARTUP).st_mode))
    atomic(DEST+'/receipt.json',json.dumps(receipt,sort_keys=True).encode('ascii'))
    try:
        for name in FILES:atomic(DEST+'/'+name,read(source+'/'+name),0o700 if name=='start.sh' else 0o600)
        atomic(DEST+'/manifest.sha256',read(source+'/manifest.sha256'))
        candidate=DEST+'/startup.candidate';atomic(candidate,updated,receipt['startup_mode'])
        subprocess.check_call(['/bin/sh','-n',candidate])
        # Recheck immediately before replacing the startup script; preserve later edits.
        if digest(read(STARTUP))!=receipt['original_sha']:raise RuntimeError('SSH startup changed during preparation')
        atomic(STARTUP,updated,receipt['startup_mode'])
        start()
    except Exception:
        if digest(read(STARTUP))==receipt['installed_sha']:atomic(STARTUP,original,receipt['startup_mode'])
        # Retain receipt/backups for review or recovery; never erase evidence of a failed install.
        raise
    print('Installed controller; network workaround remains OFF. Undo: python '+DEST+'/install.py uninstall')

def uninstall():
    safe(DEST,True);safe(STARTUP)
    receipt=json.loads(read(DEST+'/receipt.json').decode('ascii'))
    current=digest(read(STARTUP))
    if current not in (receipt['installed_sha'],receipt['original_sha']):raise RuntimeError('SSH startup has later changes; guarded uninstall refuses to overwrite them')
    original=read(DEST+'/startup.before')
    if digest(original)!=receipt['original_sha']:raise RuntimeError('startup backup checksum mismatch')
    stop()
    if digest(read(STARTUP))!=current:raise RuntimeError('SSH startup changed during uninstall')
    if current==receipt['installed_sha']:atomic(STARTUP,original,receipt['startup_mode'])
    # Only our fixed directory is removed, after networking and startup were restored.
    shutil.rmtree(DEST)
    print('Removed companion; original SSH startup restored')

def main():
    if os.geteuid()!=0 or sys.platform not in ('linux','linux2'):raise RuntimeError('run on the rooted TV as root')
    if len(sys.argv)!=2 or sys.argv[1] not in ('install','uninstall','start','status'):raise RuntimeError('usage: install.py install|uninstall|start|status')
    fd=os.open('/tmp/plx-usb-install.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600);fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    # Python 2 inherits descriptors by default; the detached controller must not
    # retain this installer lock after the installer exits.
    fcntl.fcntl(fd,fcntl.F_SETFD,fcntl.fcntl(fd,fcntl.F_GETFD)|fcntl.FD_CLOEXEC)
    action=sys.argv[1]
    if action=='install':install(os.path.dirname(os.path.abspath(__file__)))
    elif action=='uninstall':uninstall()
    elif action=='start':verify_package(DEST);start()
    else:print(json.dumps(rpc('status')))
if __name__=='__main__':main()
