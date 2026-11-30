from __future__ import print_function
import sys,os,subprocess,glob
sys.path.insert(0,'/tmp')
from layer6c_live_swap import require,digest,mounts,processes,PLUGINS
G='/var/palm/jail/com.beb.plxnative.debug/usr/lib/gstreamer-1.0'
S='/tmp/gstshadow'
STOCK={'libgstdecproxy.so':'e3a0edd340bd155ca751fb16e5e77065dad7068f74ca5c498f0a0821f8a58fd0','libgstfakedec.so':'ca2fa05c8ea018e8076760abef4f9bc7a3a7f63f1f29a08b6e8126d30e33b35a','libgstlxaudiodec.so':'ae11095d4496f65037ce9a36dae913e09f3249519e201f7cfb4a3905434c2c6f','libgstmatroska.so':'60a0941b44645a80eb9606cd295a327a6bf44922ac1289fc2555858e63719a3b'}
def check(root,expected):
 for n,h in expected.items():require(digest(root+'/'+n)==h,'plugin differs: '+root+'/'+n)
def original():
 require(len(mounts(G))==0,'unexpected plugin mount');check(G,STOCK);require(not os.path.exists(G+'/libgstdtsparse.so'),'unexpected original DTS parser')
def lxa(mode):subprocess.check_call(['python','/tmp/arc-jail-swap.py',mode])
mode=sys.argv[1];require(mode in ('apply','restore','verify'),'bad mode');check(S,PLUGINS)
if mode=='verify':
 lxa(mode);require(len(mounts(G))==1,'plugin bind missing');check(G,PLUGINS)
 for p in glob.glob('/proc/[0-9]*/maps'):
  try:lines=open(p).readlines()
  except IOError:continue
  for line in lines:
   if 'libgstlxaudiodec.so' in line:
    require(int(line.split()[4])==os.stat(S+'/libgstlxaudiodec.so').st_ino,'decoder plugin mapping differs');print(p,line.strip())
 print('verified active plugin directory');sys.exit(0)
a,v=processes();require(not a and not v,'audio or VENC active')
if mode=='apply':
 original();lxa(mode)
 try:
  subprocess.check_call(['/bin/mount','--bind',S,G]);require(len(mounts(G))==1,'plugin bind missing');check(G,PLUGINS)
 except Exception:
  if len(mounts(G))==1:subprocess.check_call(['/bin/umount',G])
  lxa('restore');raise
else:
 if len(mounts(G))==1:
  check(G,PLUGINS);subprocess.check_call(['/bin/umount',G])
 original();lxa(mode)
print('verified full jail',mode)
