"""Disassemble PSP BOOT.BIN .text: dis.py <start_hex> <count>"""
import struct,sys
from capstone import Cs,CS_ARCH_MIPS,CS_MODE_MIPS32,CS_MODE_LITTLE_ENDIAN
B=open(sys.argv[3] if len(sys.argv)>3 else 'work/lsw2_psp_boot.bin','rb').read()
OFF=0x74
md=Cs(CS_ARCH_MIPS,CS_MODE_MIPS32+CS_MODE_LITTLE_ENDIAN)
def dis(a,n):
    for ins in md.disasm(B[OFF+a:OFF+a+n*4],a): print(f'{ins.address:06x}  {ins.mnemonic:8s} {ins.op_str}')
if __name__=='__main__': dis(int(sys.argv[1],16),int(sys.argv[2]))
