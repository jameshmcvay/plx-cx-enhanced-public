from __future__ import print_function
import sys,os,subprocess,stat
sys.path.insert(0,'/tmp')
from layer6c_live_swap import require,digest,mounts,processes
T='/var/palm/jail/com.beb.plxnative.debug/mnt/lg/flash/data/gst_1_0_registry.arm.bin'
S='/tmp/arc-jail-test-registry.bin'
H='/mnt/lg/flash/data/gst_1_0_registry.arm.bin'
OLD='6ba61af3695ab0dec8aa0fc701248bc5f53c4fbe6373175cd2726045706b7d84'
NEW='940f122801502dac4d592792887d0ce239d66335abca4def944aa851709f43f3'
def full(mode):subprocess.check_call(['python','/tmp/arc-jail-full-swap.py',mode])
def original():require(len(mounts(T))==0 and digest(T)==OLD,'original registry changed')
def bound():require(len(mounts(T))==1 and os.stat(T).st_ino==os.stat(S).st_ino and os.stat(T).st_dev==os.stat(S).st_dev,'registry bind differs')
mode=sys.argv[1];require(mode in ('apply','restore','verify'),'bad mode')
if mode=='verify':bound();full(mode);print('verified temporary registry');sys.exit(0)
a,v=processes();require(not a and not v,'audio or VENC active')
if mode=='apply':
 original();require(digest(H)==NEW,'activated registry changed');require(not os.path.lexists(S),'registry staging exists')
 st=os.stat(T);require(stat.S_ISREG(st.st_mode),'registry not regular')
 with os.fdopen(os.open(S,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:f.write(open(H,'rb').read())
 os.chown(S,st.st_uid,st.st_gid)
 try:
  full(mode);subprocess.check_call(['/bin/mount','--bind',S,T]);bound();require(digest(T)==NEW,'registry contents differ')
 except Exception:
  if len(mounts(T))==1:bound();subprocess.check_call(['/bin/umount',T])
  full('restore');os.unlink(S);raise
else:
 if len(mounts(T))==1:bound();subprocess.check_call(['/bin/umount',T])
 original();full(mode)
 if os.path.exists(S):os.unlink(S)
print('verified registry',mode)
