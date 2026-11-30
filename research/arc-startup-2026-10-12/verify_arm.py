"""Verify the exact image and execute 256 ARM/Thumb connection cases; no TV access."""
from pathlib import Path
import argparse,struct,itertools,json,hashlib
from arm_machine import Machine,REGS,CTX,RENDER
from unicorn.arm_const import UC_ARM_REG_SP,UC_ARM_REG_PC
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from build_patch import INPUT_SHA256,OUTPUT_SHA256
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('input',type=Path)
parser.add_argument('candidate',type=Path)
args=parser.parse_args()
old=args.input.read_bytes();new=args.candidate.read_bytes()
assert hashlib.sha256(old).hexdigest()==INPUT_SHA256
assert hashlib.sha256(new).hexdigest()==OUTPUT_SHA256
allowed=[(0x64,0x6c),(0x13bba,0x13bbe),(0x1eb20,0x1eb40)]
assert len(old)==len(new) and all(a==b or any(lo<=i<hi for lo,hi in allowed) for i,(a,b) in enumerate(zip(old,new)))
assert struct.unpack_from('<II',new,0x64)==(0x1eb40,0x1eb40)
assert new[0x1eb40:]==old[0x1eb40:]
ins=next(Cs(CS_ARCH_ARM,CS_MODE_THUMB).disasm(new[0x13bba:0x13bbe],0x13bba));assert ins.mnemonic=='bl' and int(ins.op_str.lstrip('#'),16)==0x1eb20
class Rig(Machine):
 fail=False
 def setup(self):
  super().setup();self.policy={'codec':2,'spdif':3,'arc':4,'earc':(0,0,0,0,0,0)}
 def hook(self,u,addr,size,unused):
  if addr==self.base+0x13688:
   self.trace.append(('native-disconnect-cleanup',));self.ret();return
  name=self.stubs.get(addr)
  if name:
   assert u.reg_read(UC_ARM_REG_SP)%8==0,'ABI stack alignment'
   if name=='memset':
    dest,val,size=[u.reg_read(r) for r in REGS[:3]]
    u.mem_write(dest,bytes([val&255])*size);self.ret(dest);return
   if name=='KADP_AUDIO_SetProtectMode':
    assert u.reg_read(REGS[0])==RENDER,'wrong renderer handle'
   if name=='KADP_AUDIO_ConnectOutput' and self.fail:
    self.trace.append(('connect-failed',));self.ret(-5);return
  super().hook(u,addr,size,unused)
count=0
for base,fail in itertools.product((0x10000000,0x22000000),(False,True)):
 a,b=Rig(old,base),Rig(new,base);a.fail=b.fail=fail
 for output,result,previous,exists in itertools.product((2,3),(0,1),range(8),(False,True)):
  try:before=a.connection(output,result,previous,exists);after=b.connection(output,result,previous,exists)
  except Exception:
   print('case',base,fail,output,result,previous,exists,'PC',hex(a.u.reg_read(UC_ARM_REG_PC)),hex(b.u.reg_read(UC_ARM_REG_PC)));raise
  assert before[0]==after[0]
  expected=list(before[1])
  if output==3 and result==1 and exists and not fail:
   i=next(i for i,t in enumerate(expected) if t[0]=='KADP_AUDIO_ConnectOutput')
   actual=after[1][i+1]
   assert actual[0]=='KADP_AUDIO_SetProtectMode' and actual[1]==0
   expected.insert(i+1,actual)
  assert tuple(expected)==after[1],(output,result,previous,exists,fail,before,after)
  count+=1
report={'actual_arm_thumb_cases_passed':count,'checks':['native connection function at two ASLR bases; unchanged disconnect-cleanup helper modeled','all callee-saved registers and stack preserved','8-byte stack alignment at external calls','connection failures preserve native return and skip repair','SPDIF and PCM paths unchanged','ARC ES success clears exact renderer protection after native connect','changes confined to guarded hook, zero padding and RX segment sizes'],'hardware':'not exercised by this offline check; see evidence/verification.json'}
print(json.dumps(report,indent=2))
