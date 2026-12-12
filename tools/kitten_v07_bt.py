#!/usr/bin/env python3
"""V07: test the upstream RAM IRQ-entry workaround for dual-core XIP faults.
V06 hardware crash on PAIR: vec=1, PC=00000470, ETM=0000046F,
RETS=02000540, STG=2, C1=3, LATE=0, BT=1. The V06 disassembly
has isr_timer5 at 0200046e and lcd_sync at 02000530.
Optimist f7b4ce6 firmware/hal/fm1_isr.S documents the same one-bit
address corruption on TIMER5 entry with CPU1 running.
This is a candidate workaround, not a proven hardware repair.
"""
from pathlib import Path
import sys
src=Path(sys.argv[1])/"firmware/src"
hal=Path(sys.argv[1])/"firmware/hal"
def edit(p,old,new):
    s=p.read_text()
    if s.count(old)!=1:
        raise RuntimeError(f"{p}: expected one {old!r}, found {s.count(old)}")
    p.write_text(s.replace(old,new))

# Use the existing copied, PC-guarded .c1_text executable SRAM region.
# Keep the ISR's ABI and priorities; use upstream's indirect far call.
# .ram_text remains call-free and reserved for flash-off execution.
p=hal/"fm1_isr.S"
edit(p, r'.section .text.\name,"ax",@progbits',
        r'.section .c1_text.irq.\name,"ax",@progbits')
edit(p, r'call \body', 'r3 = '+r'\body'+'\n\tcall r3')

# Queue PAIR from the UI; only initiate the radio operation in the
# main loop after draining the pending LCD SPI DMA. Never block the
# high-priority BR slot IRQs or change the DSP/clock/voltage settings.
p=src/"bt/bt_audio.c"
edit(p, "static uint8_t bta_seen;", """static uint8_t bta_seen;
static uint8_t kitten_bt_pair_pending;
static uint8_t kitten_bt_pair_addr[6];""")
edit(p, "static void bta_stop(void)\n{", """static void bta_stop(void)
{
    kitten_bt_pair_pending = 0;""")
edit(p, "static void bta_hangup(void)", "static void bta_hangup(void)") # anchor check
edit(p, "    bta_seen = BTA_W_NONE;                              /* (let go: nothing to say) */",
        "    kitten_bt_pair_pending = 0;\n    bta_seen = BTA_W_NONE;                              /* (let go: nothing to say) */")
edit(p, "        kitten_bt_quiet_begin();\n        bta_retry_pending = bta_retry_wait = 0;",
        "        kitten_bt_pair_pending = 0;\n        kitten_bt_quiet_begin();\n        bta_retry_pending = bta_retry_wait = 0;")
edit(p, """static int bta_user_page(const uint8_t a[6])
{
    bta_retry_pending = 1;
    bta_retry_wait = 0;
    return bta_page(a);
}""", """static int bta_user_page(const uint8_t a[6])
{
    if (bta.mode == BTA_OFF) return 0;
    ble_cpy(kitten_bt_pair_addr, a, 6);
    kitten_bt_pair_pending = 1;
    bta_retry_pending = bta_retry_wait = 0;
    return 1;
}
static void kitten_bt_pair_tick(void)
{
    if (!kitten_bt_pair_pending) return;
    kitten_bt_pair_pending = 0;
    if (bta.mode == BTA_OFF) return;
    bta_retry_pending = 1;
    bta_retry_wait = 0;
    (void)bta_page(kitten_bt_pair_addr);
}""")
p=src/"main.c"
edit(p,"        (void)bta_rejoin();\n        bta_retry_tick();",
"""        if (kitten_bt_pair_pending) {
            felucca_dbg.stage = 10;
            lcd_sync();
            kitten_bt_pair_tick();
        } else {
            (void)bta_rejoin();
        }
        bta_retry_tick();""")
print("V07: TIMER5 and ALNK0 ISR entries in copied executable SRAM; PAIR queued and LCD DMA drained in main loop; V06 protections retained.")
