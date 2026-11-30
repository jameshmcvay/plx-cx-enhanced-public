"""ARM emulation helper preserved from the Layer6c verification rig; modeled KADP calls."""
import struct
import armplt
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import *
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
        UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
        UC_ARM_REG_R12]
CTX, EARC, RENDER, LOGFD = 0x40001000, 0x40003000, 0x40004000, 0x40005000
SP, STOP = 0x50008000, 0x60000000


def check(value, message):
    if not value:
        raise AssertionError(message)


def u32(data, off):
    return struct.unpack_from('<I', data, off)[0]


class Machine:
    def __init__(self, data, base=0x10000000):
        self.base = base
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u = self.u
        u.mem_map(base, 0x40000)
        phoff = u32(data, 28)
        for i in range(struct.unpack_from('<H', data, 44)[0]):
            p = struct.unpack_from('<8I', data, phoff+32*i)
            if p[0] == 1:
                u.mem_write(base+p[2], bytes(data[p[1]:p[1]+p[4]]))
        u.mem_map(0x40000000, 0x10000)
        u.mem_map(0x50000000, 0x10000)
        u.mem_map(STOP, 0x1000)
        self.word(base+0x2ed0c+0x2d0, LOGFD)
        self.word(LOGFD, 1)
        _, _, stubs = armplt.resolve_bytes(data)
        self.stubs = {base+k: v for k, v in stubs.items()}
        u.hook_add(UC_HOOK_CODE, self.hook)
        self.pristine = u.context_save()
        self.trace = []
        self.kind = None

    def word(self, addr, value):
        self.u.mem_write(addr, struct.pack('<I', value & 0xffffffff))

    def read(self, addr):
        return u32(self.u.mem_read(addr, 4), 0)

    def ret(self, value=0):
        self.u.reg_write(UC_ARM_REG_R0, value & 0xffffffff)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, addr, size, unused):
        if self.kind == 'outer' and addr == self.base+0x13a68:
            self.trace.append(('renderer', u.reg_read(REGS[1]), u.reg_read(REGS[2])))
            self.ret()
            return
        if self.kind == 'outer' and addr == self.base+0x12d94:
            self.ret()  # separate soundbar configuration; out of this test's scope
            return
        if self.kind == 'outer' and addr == self.base+0x10118:
            self.ret()  # separate lipsync helper, bytes unchanged
            return
        name = self.stubs.get(addr)
        if name is None:
            return
        if name in ('_lxao_find_lipsync_output_type', '_lxao_find_lipsync_output_type_arc', '_lxao_get_earc_iec_output'):
            offset = {'_lxao_find_lipsync_output_type':0x12c50,
                      '_lxao_find_lipsync_output_type_arc':0x13e1c,
                      '_lxao_get_earc_iec_output':0x13dec}[name]
            u.reg_write(UC_ARM_REG_PC, self.base+offset+1)
            return
        args = [u.reg_read(r) for r in REGS[:4]]
        if name == 'KADP_LOGM_WriteLog':
            self.ret()
            return
        if name == 'KADP_AUDIO_GetOutputConnectConfig':
            self.word(args[3], 1)
        elif name == 'KADP_AUDIO_GetSoundBarStatus':
            self.word(args[1], self.policy.get('sbar', 0))
            self.word(args[1]+16, self.policy.get('sframe', 0))
        elif name == 'KADP_AUDIO_GetIecOutput':
            self.word(args[2], self.policy['spdif' if args[1] == 2 else 'arc'])
        elif name == 'KADP_AUDIO_GetEarcOutputInfo':
            u.mem_write(args[1], struct.pack('<6I', *self.policy['earc']))
        elif name == 'KADP_AUDIO_GetDecodedInfo':
            self.word(args[1]+4, self.policy['codec'])
            self.word(args[1]+0x28, self.policy.get('esavail', 1))
        elif name in ('KADP_AUDIO_SetLipsync', 'KADP_AUDIO_EnableLipsync'):
            pass
        elif name in ('KADP_AUDIO_SetProtectMode', 'KADP_AUDIO_ConnectOutput', 'KADP_AUDIO_DisconnectOutput', 'KADP_AUDIO_SetIecOutEncodedType'):
            if name in ('KADP_AUDIO_ConnectOutput', 'KADP_AUDIO_DisconnectOutput'):
                detail = tuple(self.read(args[2]+i*4) for i in range(4))
                self.trace.append((name, args[1], detail))
            else:
                self.trace.append((name, args[1], args[2]))
        else:
            raise AssertionError('unmodeled external call '+name)
        self.ret()

    def setup(self):
        u = self.u
        u.context_restore(self.pristine)
        u.mem_write(CTX, bytes(0x500))
        u.mem_write(RENDER, bytes(0x100))
        u.mem_write(SP-0x400, bytes(0x800))
        for n, r in enumerate(REGS):
            u.reg_write(r, 0x77110000+n)
        u.reg_write(UC_ARM_REG_SP, SP)
        u.reg_write(UC_ARM_REG_LR, STOP+1)
        self.trace = []
        self.policy = {}

    def run(self, entry):
        u = self.u
        u.emu_start(self.base+entry+1, STOP, count=10000)
        check(u.reg_read(UC_ARM_REG_PC) == STOP, 'instruction limit / missing return')
        check(u.reg_read(UC_ARM_REG_SP) == SP, 'stack balance')
        for n in range(4, 12):
            check(u.reg_read(REGS[n]) == 0x77110000+n, 'callee-saved register r%d' % n)
        return u.reg_read(REGS[0]), tuple(self.trace)

    def mapper(self, arc, codec, conf, ms12=0, flag=0, earc=None):
        self.setup()
        self.kind = 'mapper'
        self.word(CTX+0xf8, ms12)
        self.word(SP+36, flag)
        self.word(SP+40, EARC if earc is not None else 0)
        if earc is not None:
            self.u.mem_write(EARC, struct.pack('<6I', *earc))
        for r, v in zip(REGS[:4], (CTX, conf, 0, codec)):
            self.u.reg_write(r, v)
        return self.run(0x13e1c if arc else 0x12c50)

    def outer(self, codec, spdif, arc, earc=(0,0,0,0,0,0), **guards):
        self.setup()
        self.kind = 'outer'
        self.policy = dict(codec=codec, spdif=spdif, arc=arc, earc=earc, **guards)
        for off, value in [(4, guards.get('mixer',0)), (8,1), (12,guards.get('mute',0)),
                           (0x24,CTX), (0x2c,RENDER), (0x7c,0), (0xa0,guards.get('speed',1000)),
                           (0xb8,guards.get('nodelay',0)), (0xfc,guards.get('main',1))]:
            self.word(CTX+off, value)
        self.u.reg_write(REGS[0], CTX)
        return self.run(0x13fdc)

    def connection(self, output, result, previous, renderer=True):
        self.setup()
        self.kind = 'connection'
        for off, v in [(8,1), (0x24,CTX), (0x2c,RENDER if renderer else 0),
                       (0x11c,previous), (0x120,previous)]:
            self.word(CTX+off, v)
        for r, v in zip(REGS[:4], (CTX, output, result, 0)):
            self.u.reg_write(r, v)
        return self.run(0x13a68)
