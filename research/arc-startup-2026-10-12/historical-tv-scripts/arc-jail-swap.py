from __future__ import print_function
import sys,subprocess,os,glob
sys.path.insert(0,'/tmp')
from layer6c_live_swap import LIVE,NEW_SHA,STOCK_SHA,require,digest,mounts,processes
TARGET='/var/palm/jail/com.beb.plxnative.debug/usr/lib/liblxa.so.2.0.0'
CAND='/tmp/arc-protection-bbefbf710e3a.so.2.0.0';SHA='bbefbf710e3a603dbaf637d60c11e4515eadbe2389d5465f4031f197e3af3e48'
mode=sys.argv[1];require(mode in ('apply','restore','verify'),'bad mode')
require(open('/proc/sys/kernel/random/boot_id').read().strip()=='65f2f6b5-8a2f-4f99-a12c-ec7395cc1074','boot changed')
require(digest(LIVE)==NEW_SHA and len(mounts(LIVE))==1,'host baseline changed')
require(digest(CAND)==SHA,'candidate mismatch')
if mode=='verify':
 require(digest(TARGET)==SHA and len(mounts(TARGET))==1,'jail mapping changed')
 inode=os.stat(CAND).st_ino;found=[]
 for path in glob.glob('/proc/[0-9]*/maps'):
  try: lines=open(path).readlines()
  except IOError: continue
  for line in lines:
   if 'liblxa.so' in line:
    print(path,line.strip())
    if int(line.split()[4])==inode: found.append(path)
 require(found,'candidate is not mapped by any live process')
 print('verified active candidate inode',inode)
 sys.exit(0)
a,v=processes();require(not a and not v,'audio pipeline or memory consumer active')
sha=digest(TARGET);count=len(mounts(TARGET));print('before',mode,sha,count)
if mode=='apply':
 require(sha==STOCK_SHA and count==0,'unexpected original jail library')
 subprocess.check_call(['/bin/mount','--bind',CAND,TARGET])
 require(digest(TARGET)==SHA and len(mounts(TARGET))==1,'jail bind verification failed')
else:
 if sha==STOCK_SHA and count==0: print('original jail already restored');sys.exit(0)
 require(sha==SHA and count==1,'unexpected mounted jail library')
 subprocess.check_call(['/bin/umount',TARGET])
 require(digest(TARGET)==STOCK_SHA and len(mounts(TARGET))==0,'original jail restoration failed')
print('verified',mode,digest(TARGET))
