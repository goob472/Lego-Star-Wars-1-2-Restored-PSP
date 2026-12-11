/* bh_abi.c - bh_call() (see bh_abi.h).  Auto-linked by inject.py, dropped by --gc-sections if unused. */
#include "bh_abi.h"
/* The PSP compiler allocates registers across calls: some game functions (0x14f7c0, 0x13f25c, 0x549e8, 0x15a3cc ...; list:
 * tools/check_clobbers.py) overwrite $s0-$s7 / $f20+ without saving them. Only $sp survives every call, so everything the
 * caller needs is kept relative to it. Call such functions through bh_call only. */
__asm__(".section .text.bh_call,\"ax\",@progbits\n.align 2\n.globl bh_call\n.type bh_call,@function\nbh_call:\n"
        ".set push\n.set noreorder\n.set noat\n.set oddspreg\n"
        "move $8,$29\n addiu $29,$29,-128\n addiu $1,$0,-16\n and $29,$29,$1\n"   /* sp 16-aligned: game code uses lv.q/sv.q on its stack */
        "sw $8,16($29)\n sw $6,20($29)\n sw $31,24($29)\n"
        "sw $16,28($29)\n sw $17,32($29)\n sw $18,36($29)\n sw $19,40($29)\n sw $20,44($29)\n sw $21,48($29)\n sw $22,52($29)\n sw $23,56($29)\n sw $30,60($29)\n swc1 $f20,64($29)\n swc1 $f21,68($29)\n swc1 $f22,72($29)\n swc1 $f23,76($29)\n swc1 $f24,80($29)\n swc1 $f25,84($29)\n swc1 $f26,88($29)\n swc1 $f27,92($29)\n swc1 $f28,96($29)\n swc1 $f29,100($29)\n swc1 $f30,104($29)\n swc1 $f31,108($29)\n "
        "move $25,$4\n move $3,$5\n"
        "lw $8,64($3)\n lw $9,68($3)\n lw $10,72($3)\n lw $11,76($3)\n"
        "sw $8,0($29)\n sw $9,4($29)\n sw $10,8($29)\n sw $11,12($29)\n"
        "lwc1 $f12,32($3)\n lwc1 $f13,36($3)\n lwc1 $f14,40($3)\n lwc1 $f15,44($3)\n"
        "lwc1 $f16,48($3)\n lwc1 $f17,52($3)\n lwc1 $f18,56($3)\n lwc1 $f19,60($3)\n"
        "lw $8,16($3)\n lw $9,20($3)\n lw $10,24($3)\n lw $11,28($3)\n"
        "lw $4,0($3)\n lw $5,4($3)\n lw $6,8($3)\n lw $7,12($3)\n"
        "jalr $25\n nop\n"
        "lw $6,20($29)\n sw $2,0($6)\n sw $3,4($6)\n swc1 $f0,8($6)\n"
        "lw $16,28($29)\n lw $17,32($29)\n lw $18,36($29)\n lw $19,40($29)\n lw $20,44($29)\n lw $21,48($29)\n lw $22,52($29)\n lw $23,56($29)\n lw $30,60($29)\n lwc1 $f20,64($29)\n lwc1 $f21,68($29)\n lwc1 $f22,72($29)\n lwc1 $f23,76($29)\n lwc1 $f24,80($29)\n lwc1 $f25,84($29)\n lwc1 $f26,88($29)\n lwc1 $f27,92($29)\n lwc1 $f28,96($29)\n lwc1 $f29,100($29)\n lwc1 $f30,104($29)\n lwc1 $f31,108($29)\n "
        "lw $31,24($29)\n lw $8,16($29)\n jr $31\n move $29,$8\n"
        ".set pop\n.size bh_call,.-bh_call\n");
