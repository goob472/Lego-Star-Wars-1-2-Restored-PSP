/* bh_power_stubs.S - import stubs for the scePower library entry (BOOT.BIN import entry 0x00218b0c).
 * The entry's NID and stub arrays are moved here (bh_power.c) so it can import a second function.
 * The PSP module loader overwrites each 8-byte stub with the jump/syscall to the firmware function;
 * the order must match bh_power_nids[]. */
    .set noreorder
    .section .text.bh_power_stubs,"ax",@progbits
    .align 2
    .globl bh_power_stubs
    .globl bh_pwr_stub_regcb
    .globl bh_pwr_stub_setclock
bh_power_stubs:
bh_pwr_stub_regcb:          /* NID 0x04B7766E scePowerRegisterCallback(slot, cbid) */
    jr $ra
    nop
bh_pwr_stub_setclock:       /* NID 0x737486F2 scePowerSetClockFrequency(cpu, ram, bus) */
    jr $ra
    nop
