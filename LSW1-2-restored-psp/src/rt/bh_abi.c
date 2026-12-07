/* bh_abi.c - bh_call() (see bh_abi.h).  Auto-linked by inject.py, dropped by --gc-sections if unused. */
#include "bh_abi.h"
__asm__(".section .text.bh_call,\"ax\",@progbits\n.align 2\n.globl bh_call\n.type bh_call,@function\nbh_call:\n"
        ".set push\n.set noreorder\n.set noat\n"
        "addiu $29,$29,-48\n sw $31,44($29)\n sw $16,40($29)\n sw $17,36($29)\n"
        "move $17,$29\n addiu $1,$0,-16\n and $29,$29,$1\n"   /* sp 16-aligned: game code uses lv.q/sv.q on its stack */
        "move $16,$6\n move $25,$4\n move $3,$5\n"
        "lw $8,64($3)\n lw $9,68($3)\n lw $10,72($3)\n lw $11,76($3)\n"
        "sw $8,0($29)\n sw $9,4($29)\n sw $10,8($29)\n sw $11,12($29)\n"
        "lwc1 $f12,32($3)\n lwc1 $f13,36($3)\n lwc1 $f14,40($3)\n lwc1 $f15,44($3)\n"
        "lwc1 $f16,48($3)\n lwc1 $f17,52($3)\n lwc1 $f18,56($3)\n lwc1 $f19,60($3)\n"
        "lw $8,16($3)\n lw $9,20($3)\n lw $10,24($3)\n lw $11,28($3)\n"
        "lw $4,0($3)\n lw $5,4($3)\n lw $6,8($3)\n lw $7,12($3)\n"
        "jalr $25\n nop\n"
        "sw $2,0($16)\n sw $3,4($16)\n swc1 $f0,8($16)\n"
        "move $29,$17\n lw $17,36($29)\n lw $16,40($29)\n lw $31,44($29)\n jr $31\n addiu $29,$29,48\n"
        ".set pop\n.size bh_call,.-bh_call\n");
