#!/usr/bin/env python3
"""V06 experimental: keep CPU1 alive; defer DSP jobs during BR discovery/pairing.
No voltage/clock changes, no runtime core reset and no removal of V05 flash guards.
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

# Gate only DSP job submission, not the physical core or its reported state.
# The audio ISR already falls back to CPU0 if cpu1_run returns zero.
p=src/"bt/bt_audio.h"
edit(p,"static int kitten_bt_flash_blocked(void);",
     """static int kitten_bt_flash_blocked(void);
static volatile uint8_t kitten_bt_core_quiet;
static int kitten_bt_rf_ready(void);""")
p=src/"cpu1.c"
edit(p,"static int cpu1_run(cpu1_job_t fn, uint32_t arg) { return cpu1_state == CPU1_OK ? fm1_cpu1_run(fn, arg) : 0; }",
     """static int cpu1_run(cpu1_job_t fn, uint32_t arg)
{
#ifdef KITTEN_NATIVE_BT
    if (kitten_bt_core_quiet) return 0;
#endif
    return cpu1_state == CPU1_OK ? fm1_cpu1_run(fn, arg) : 0;
}""")
# Reduce shared-bus polling pressure while CPU1 waits in RAM.
p=hal/"fm1_cpu1.h"
edit(p,"        uint32_t j = fm1_c1_job;",
     """        uint32_t j;
        __asm__ volatile(".rept 32\\n\\tnop\\n\\t.endr" ::: "memory");
        j = fm1_c1_job;""")

# Only allow dual-core discovery if all radio initialization completed at boot.
# Never try the cold RF program under a live second core.
p=src/"bt/bt_inq.c"
edit(p,"static int bti_prepare(uint32_t mode)",
     """static int kitten_bt_rf_ready(void)
{
    return bti_st.rf_up && bti.bredr_up && bti.le_up;
}
static int bti_prepare(uint32_t mode)""")
edit(p,"    if (bti_busy())\n        return 0;\n    if (!bti_radio_up())",
     """    if (bti_busy())
        return 0;
    if (cpu1_on() && !kitten_bt_rf_ready()) {
        bti_st.phase = BTI_NEED_BOOT;
        return 0;
    }
    if (!bti_radio_up())""")
p=src/"kitten_native_bt_menu.h"
edit(p,'kb_scan_error==5 ? "CORE2 OFF"','kb_scan_error==5 ? "RF NOT READY"')
edit(p,"if (cpu1_on()) { kb_scan_error=5; return; }",
     "if (cpu1_on() && !kitten_bt_rf_ready()) { kb_scan_error=5; return; }")

# Start the quiet window before any scan, page or retry; the main loop
# resumes DSP jobs after 400 ms of stable streaming or idle radio.
p=src/"bt/bt_audio.c"
edit(p,"static uint32_t bta_retry_at;",
     """static uint32_t bta_retry_at;
static uint32_t kitten_bt_quiet_at;
static uint8_t kitten_bt_quiet_wait;
static void kitten_bt_quiet_begin(void)
{
    kitten_bt_core_quiet = 1;
    kitten_bt_quiet_wait = 0;
    RING_PUBLISH();
}
static void kitten_bt_quiet_tick(void)
{
    if (!kitten_bt_core_quiet) return;
    if (bti_busy() && bta_state() != BTA_S_STREAMING) {
        kitten_bt_quiet_wait = 0;
        return;
    }
    if (!kitten_bt_quiet_wait) {
        kitten_bt_quiet_at = fm1_ms;
        kitten_bt_quiet_wait = 1;
        return;
    }
    if ((uint32_t)(fm1_ms - kitten_bt_quiet_at) >= 400u) {
        RING_PUBLISH();
        kitten_bt_core_quiet = 0;
        kitten_bt_quiet_wait = 0;
    }
}""")
edit(p,"static int bta_page(const uint8_t a[6])\n{",
     """static int bta_page(const uint8_t a[6])
{
    kitten_bt_quiet_begin();""")
edit(p,"        bta_retry_pending = bta_retry_wait = 0;\n        if (bti_busy())",
     """        kitten_bt_quiet_begin();
        bta_retry_pending = bta_retry_wait = 0;
        if (bti_busy())""")
p=src/"main.c"
edit(p,"        bta_retry_tick();",
     """        bta_retry_tick();
        kitten_bt_quiet_tick();""")
# Show the distinction between powered and temporarily not rendering.
p=src/"ui_menu.c"
edit(p,'cv_text(xv + 8, y + 30, &FONT_S, "NOT RUNNING", C_AMB);',
     '''cv_text(xv + 8, y + 30, &FONT_S, "NOT RUNNING", C_AMB);
#ifdef KITTEN_NATIVE_BT
                else if (i == MI_CPU1 && kitten_bt_core_quiet)
                    cv_text(xv + 8, y + 30, &FONT_S, "BT WAIT", C_AMB);
#endif''')
print("V06: prewarmed RF only with CPU1; cooperative DSP pause during scan/pair; no core reset or voltage changes.")
