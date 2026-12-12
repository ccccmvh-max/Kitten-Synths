#!/usr/bin/env python3
"""V04: restore V02 audio; guard scan and add one bounded connection retry."""
from pathlib import Path
import sys
src=Path(sys.argv[1])/"firmware/src"
def edit(p,old,new):
    s=p.read_text()
    if s.count(old)!=1:
        raise RuntimeError(f"{p}: expected one {old!r}, got {s.count(old)}")
    p.write_text(s.replace(old,new))
p=src/"bt/bt_acl.c"
# Clear partial PCM, packets and codec state when there is no stream.
edit(p,"        ba_pcm_cnt = 0;\n        return 0;","        ba_pcm_cnt = ba_mlen = ba_mn = 0;\n        ba_sbc_init_done = 0;\n        return 0;")
# Keep the V02 encoder, sample rate and bitpool. Drop incomplete packets
# if the radio's slot mode changes during assembly.
edit(p,"            uint8_t frame[128];\n            uint32_t slen = bt_sbc_encode(&ba_sbc, ba_pcm_acc, frame), k;",
'''            uint8_t frame[128];
            uint32_t target = bp.slots5 == 2u ? BA_MFRAMES : 1u;
            uint32_t slen, k;
            if (ba_mn >= target || ba_mlen > sizeof ba_mbuf)
                ba_mn = ba_mlen = 0;
            slen = bt_sbc_encode(&ba_sbc, ba_pcm_acc, frame);
            if (!slen || slen > sizeof frame || slen > sizeof ba_mbuf - ba_mlen) {
                ba_mn = ba_mlen = ba_pcm_cnt = 0;
                continue;
            }''')
edit(p,"if (++ba_mn == (bp.slots5 == 2u ? BA_MFRAMES : 1u))","if (++ba_mn >= target)")
p=src/"bt/bt_page.c"
edit(p,"    bp_mq.r = bp_mq.w;                            /* (a new link: no audio queued) */\n    ba_reset();","    ba_reset();\n    RING_PUBLISH();\n    bp_mq.r = bp_mq.w;                            /* audio producer now sees no ready link */")
edit(p,"    bp_mq.n[k] = (uint16_t)len;\n    bp_mq.w++;","    bp_mq.n[k] = (uint16_t)len;\n    RING_PUBLISH();\n    bp_mq.w++;")
edit(p,"            n = bp_mq.n[q];\n            for (k = 0; k < n; k++)","            RING_PUBLISH();\n            n = bp_mq.n[q];\n            if (!n || n > BP_MQB || n > BP_TXB) { bp_mq.r++; bp.mq_drop++; continue; }\n            for (k = 0; k < n; k++)")
# Guard a known reproducible trigger, not a claim of a dual-core fix.
p=src/"kitten_native_bt_menu.h"
edit(p,'kb_scan_error==4 ? "REBOOT BT" : "RADIO TIMEOUT"','kb_scan_error==4 ? "REBOOT BT" : kb_scan_error==5 ? "CORE2 OFF" : "RADIO TIMEOUT"')
edit(p,"            kb_index=0; kb_scan_error=0; bta_scan(1); kb_scan_at=fm1_ms;",
'''            if (cpu1_on()) { kb_scan_error=5; return; }
            kb_index=0; kb_scan_error=0; bta_scan(1); kb_scan_at=fm1_ms;''')
# Retry only a user-requested connection, once, while radio is idle.
p=src/"bt/bt_audio.c"
edit(p,"static uint8_t bta_seen;","static uint8_t bta_seen;\nstatic uint8_t bta_retry_pending, bta_retry_wait;\nstatic uint32_t bta_retry_at;")
edit(p,"    bta.mode = BTA_OFF;","    bta.mode = BTA_OFF;\n    bta_retry_pending = bta_retry_wait = 0;")
edit(p,"    bta.tried = 0;\n}\nstatic int bta_page","    bta.tried = 0;\n    bta_retry_pending = bta_retry_wait = 0;\n}\nstatic int bta_page")
edit(p,"    if (on) {\n        if (bti_busy())","    if (on) {\n        bta_retry_pending = bta_retry_wait = 0;\n        if (bti_busy())")
edit(p,"static void bta_pick(uint32_t i)","""static int bta_user_page(const uint8_t a[6])
{
    bta_retry_pending = 1;
    bta_retry_wait = 0;
    return bta_page(a);
}
static void bta_pick(uint32_t i)""")
edit(p,"    (void)bta_page(bta.d[i].addr);","    (void)bta_user_page(bta.d[i].addr);")
edit(p,"    if (!ba.rejoin || bti_busy() || !bta.have_last)","    if (bta.mode == BTA_OFF || !ba.rejoin || bti_busy() || !bta.have_last)")
edit(p,"static void bta_output(int bt)","""static void bta_retry_tick(void)
{
    uint32_t state;
    if (!bta_retry_pending || bta.mode == BTA_OFF || !bta.have_last)
        return;
    state = bta_state();
    if (state == BTA_S_STREAMING || state == BTA_S_REFUSED) {
        bta_retry_pending = bta_retry_wait = 0;
        return;
    }
    if (state != BTA_S_FAILED || bti_busy()) {
        bta_retry_wait = 0;
        return;
    }
    if (!bta_retry_wait) {
        bta_retry_wait = 1;
        bta_retry_at = fm1_ms;
        return;
    }
    if ((uint32_t)(fm1_ms-bta_retry_at) < 500u)
        return;
    bta_retry_pending = bta_retry_wait = 0;
    (void)bta_page(bta.last);
}
static void bta_output(int bt)""")
p=src/"kitten_native_bt_menu.h"
edit(p,"else if(bta.have_last) (void)bta_page(bta.last);","else if(bta.have_last) (void)bta_user_page(bta.last);")
edit(p,'case BTA_S_FAILED: return "FAILED";','case BTA_S_FAILED: return bta_retry_pending ? "RETRYING" : "FAILED";')
p=src/"main.c"
edit(p,"        (void)bta_rejoin();","        (void)bta_rejoin();\n        bta_retry_tick();")
# UI is included before bt_audio.c in the reconstructed single translation unit.
# Declare the retry helpers in the upstream public-to-UI header.
p=src/"bt/bt_audio.h"
edit(p,"static int bta_page(const uint8_t a[6]);","static int bta_page(const uint8_t a[6]);\nstatic int bta_user_page(const uint8_t a[6]);\nstatic int bta_retrying(void);")
p=src/"bt/bt_audio.c"
edit(p,"static uint32_t bta_retry_at;","static uint32_t bta_retry_at;\nstatic int bta_retrying(void) { return bta_retry_pending != 0; }")
p=src/"kitten_native_bt_menu.h"
edit(p,'return bta_retry_pending ? "RETRYING" : "FAILED";','return bta_retrying() ? "RETRYING" : "FAILED";')
print("V04: V02 encoder restored; packet bounds; scan guard; one delayed user connection retry.")
