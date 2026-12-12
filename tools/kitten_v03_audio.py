#!/usr/bin/env python3
"""V03 experimental: keep SBC and radio media packet work out of the audio ISR."""
from pathlib import Path
import sys

src = Path(sys.argv[1]) / "firmware/src"
def replace(p, old, new):
    s = p.read_text()
    if s.count(old) != 1:
        raise RuntimeError(f"{p}: expected exactly one {old!r}")
    p.write_text(s.replace(old, new))

p = src / "bt/bt_acl.c"
s = p.read_text()
start = s.index("int bt_audio_feed(const int32_t *q15_pcm, uint32_t n)")
end = s.index("\n#endif", start)
s = s[:start] + r'''/* CPU0 audio ISR produces; CPU0 main loop consumes. The ISR never
 * encodes SBC, reads mutable radio state, or builds a media packet.
 * The bounded 512-frame ring costs 2 KiB of POOL, not the audio stack.
 * Main is the only owner of codec and packet assembly state. */
#define BA_V03_RING 512u
_Static_assert((BA_V03_RING & (BA_V03_RING-1u)) == 0u &&
               BA_V03_RING >= BT_SBC_SAMPLES_PER_FRAME, "PCM ring size");
static int16_t ba_v03_pcm[BA_V03_RING * 2u] IN_POOL;
static volatile uint32_t ba_v03_w, ba_v03_r, ba_v03_enabled;
static volatile uint32_t ba_v03_dropped;
static void ba_v03_reset_pcm(void)
{
    /* Main cannot run while the producer ISR is executing. Publish OFF
     * before touching the indices. No interrupt masking or CPU1 stop. */
    ba_v03_enabled = 0;
    RING_PUBLISH();
    ba_v03_r = ba_v03_w;
    ba_pcm_cnt = ba_mlen = ba_mn = 0;
    ba_sbc_init_done = 0;
    bp_mq.r = bp_mq.w;
    RING_PUBLISH();
}

int bt_audio_feed(const int32_t *q15_pcm, uint32_t n)
{
    uint32_t i, w, r;
    if (!ba_v03_enabled)
        return 0;
    w = ba_v03_w;
    r = ba_v03_r;
    RING_PUBLISH();
    if (w-r > BA_V03_RING || n > BA_V03_RING-(w-r)) {
        ba_v03_dropped += n;    /* never write across unread samples */
        return 1;
    }
    for (i = 0; i < n; i++) {
        uint32_t k = ((w+i) & (BA_V03_RING-1u))*2u;
        int32_t l = q15_pcm[2u*i], rr = q15_pcm[2u*i+1u];
        if (l < -32768) l = -32768; else if (l > 32767) l = 32767;
        if (rr < -32768) rr = -32768; else if (rr > 32767) rr = 32767;
        ba_v03_pcm[k] = (int16_t)l;
        ba_v03_pcm[k+1u] = (int16_t)rr;
    }
    RING_PUBLISH();
    ba_v03_w = w+n;
    return 1;
}

static void ba_v03_service(void)
{
    uint32_t budget;
    if (bta.mode == BTA_OFF || ba.stage != BA_AV_READY || ba.paused ||
        !ba.ch[BA_CH_MEDIA].dcid || bti.mode != BTI_M_CONN ||
        bti_st.phase != BTI_INQ_RUN || bp.stopping) {
        if (ba_v03_enabled)
            ba_v03_reset_pcm();
        return;
    }
    if (!ba_v03_enabled) {
        uint8_t bp_max = ba.conf[3] < BA_BITPOOL ? ba.conf[3] : (uint8_t)BA_BITPOOL;
        if (bp_max < ba.conf[2]) {
            /* Do not encode an unsupported bitpool into a fixed-size frame. */
            ba.stage = BA_FAILED;
            bp_leave();
            return;
        }
        bt_sbc_init(&ba_sbc, 44100, bp_max, 1);
        ba_sbc_init_done = 1;
        RING_PUBLISH();
        ba_v03_enabled = 1;
    }
    /* Bounded main-loop work, with the same SBC settings as V02. */
    for (budget = 0; budget < 4u; budget++) {
        uint32_t i, r = ba_v03_r, w = ba_v03_w;
        uint32_t target, slen;
        uint8_t frame[128];
        if (w-r < BT_SBC_SAMPLES_PER_FRAME)
            break;
        RING_PUBLISH();
        for (i = 0; i < BT_SBC_SAMPLES_PER_FRAME; i++) {
            uint32_t k = ((r+i) & (BA_V03_RING-1u))*2u;
            ba_pcm_acc[2u*i] = ba_v03_pcm[k];
            ba_pcm_acc[2u*i+1u] = ba_v03_pcm[k+1u];
        }
        RING_PUBLISH();
        ba_v03_r = r+BT_SBC_SAMPLES_PER_FRAME;
        target = bp.slots5 == 2u ? BA_MFRAMES : 1u;
        if (ba_mn >= target)
            ba_mlen = ba_mn = 0;
        slen = bt_sbc_encode(&ba_sbc, ba_pcm_acc, frame);
        if (!slen || slen > sizeof frame || slen > sizeof ba_mbuf-ba_mlen) {
            ba_mlen = ba_mn = 0;
            continue;
        }
        for (i = 0; i < slen; i++)
            ba_mbuf[ba_mlen+i] = frame[i];
        ba_mlen += slen;
        if (++ba_mn >= target) {
            ba_media_send(ba_mbuf, ba_mlen, ba_mn);
            ba_mlen = ba_mn = 0;
        }
    }
}
''' + s[end:]
p.write_text(s)
# Flush pending PCM and packets before resetting the link. Codec init
# is then repeated for the new negotiated link; no pairing key changes.
replace(src / "bt/bt_page.c", "    ba_reset();", "    ba_v03_reset_pcm();\n    ba_reset();")
# The ISR is only a PCM producer; the main loop owns all codec work.
replace(src / "main.c", "        (void)bta_rejoin();", "        (void)bta_rejoin();\n        ba_v03_service();")
print("V03: bounded 512-frame PCM queue, SBC and packet assembly moved out of ISR, reset on link change.")
