import sys, struct; sys.path.insert(0,'tools/harness')
from fast import Fast
BASE=0x08804000
def callfn(f, ghidra, args=(), stub_va=None):
    """run a game function from the debugger: stub = jal fn; nop; break"""
    stub = 0x09FF0000 if stub_va is None else stub_va   # scratch? check
    regs = f.call("cpu.getAllRegs")
    return regs
if __name__=="__main__":
    f=Fast.attach(45001)
    r=f.call("cpu.getAllRegs")
    print(str(r)[:1500])
