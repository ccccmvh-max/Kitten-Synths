#!/usr/bin/env python3
from pathlib import Path
import sys
root=Path(sys.argv[1]); edits={}
def replace(path, old, new):
    p=root/path
    s=edits.get(p,p.read_text())
    if s.count(old)!=1: raise RuntimeError(f'{path}: anchor count {s.count(old)}: {old[:90]}')
    edits[p]=s.replace(old,new)
f='firmware/src/slicer.c'
replace(f,'''/* One recording buffer (8 KB of the pool) for SLOOP's four tracks: 1..3 and the drum track. The LITE part has none: its SLICER
 * is off (a part added on top must not eat the pool: the build keeps 8 KiB of it spare). */
#define NSLBUF (NHEAVY + 1u)
static inline uint32_t sl_slot(uint32_t k) { return k < NHEAVY ? k : NHEAVY; }   /* (k == TRK_DRUM: the last) */
static int16_t sl_buf[NSLBUF][SL_LEN] __attribute__((section(".pool")));''','''/* Shared recording: 8192 B, one owner per render block. GATE needs no recording. */
static int16_t sl_buf[SL_LEN] __attribute__((section(".pool")));
static volatile uint32_t sl_owner = NTRK;
static int sl_eligible(uint32_t k) { return k < NHEAVY || k == TRK_DRUM; }
static uint32_t sl_mode(const track_t *t)
{
    uint32_t k = (uint32_t)(t - trk), m = (uint32_t)t->p[P_SLCR];
    return !sl_eligible(k) || (m == SL_STUT && k != sl_owner) ? SL_OFF : m;
}''')
replace(f,'static int32_t sl_dbuf[CTL];     /* the drum track\'s dry mono signal (slicer_drums) */','''static int32_t sl_dbuf[CTL];     /* the drum track's dry mono signal (slicer_drums) */

/* Called only by core 0, after events, before dispatch to core 1. Owner stays
 * fixed until both cores finish. A preset fade renders the old parameters. */
static uint32_t sl_requested(uint32_t k)
{
    const track_t *t = &trk[k];
    return (uint32_t)((k < NHEAVY && t->pold && t->xf_on && t->xf) ? t->p_old[P_SLCR] : t->p[P_SLCR]);
}
static void sl_clear_record(uint32_t k)
{
    sl_t *s = &sl[k];
    s->rp = s->loop = s->rec = s->rec_on = s->half_n = 0;
    s->half = s->w = 0;
}
static void slicer_prepare(void)
{
    uint32_t old = sl_owner, k;
    if (old < NTRK && (sl_requested(old) == SL_STUT || sl[old].w)) return;
    if (old < NTRK) sl_clear_record(old);
    sl_owner = NTRK;
    for (k = 0; k < NTRK; ++k) if (sl_eligible(k) && sl_requested(k) == SL_STUT) {
        sl_clear_record(k);
        sl_owner = k;
        break;
    }
}''')
replace(f,'uint32_t mode = (uint32_t)t->p[P_SLCR], sw;','uint32_t mode = sl_mode(t), sw;')
replace(f,'uint32_t mode = (uint32_t)t->p[P_SLCR], j, nbit','uint32_t mode = sl_mode(t), j, nbit')
replace(f,'int act = b && k != NHEAVY && (t->p[P_SLCR] != SL_OFF || s->gc || s->w);   /* (the LITE part: no buffer, no SLICER) */','''int act = b && sl_eligible(k) && (sl_mode(t) != SL_OFF || s->gc || s->w);
    if (k != sl_owner && (s->rec || s->loop || s->rec_on || s->w)) sl_clear_record(k);
    if (!b && k == sl_owner && sl_mode(t) != SL_STUT) sl_clear_record(k);''')
replace(f,'sl_seg(t, s, sl_buf[sl_slot(k)], b + i, m, left);','sl_seg(t, s, sl_buf, b + i, m, left);')
replace(f,'return s->w || (t->p[P_SLCR] == SL_STUT && s->loop);','return s->w || (sl_mode(t) == SL_STUT && s->loop);')
replace(f,'if (t->p[P_SLCR] == SL_OFF && !s->gc && !s->w) {','if (sl_mode(t) == SL_OFF && !s->gc && !s->w) {')
replace(f,'if (rp & 1u)\n                r = (r + buf[((rp >> 1) + 1u) & (SL_LEN - 1u)]) >> 1;', 'if ((rp & 1u) && (rp >> 1) + 1u < s->rec)\n                r = (r + buf[(rp >> 1) + 1u]) >> 1;')
replace('firmware/src/fx.c','    events_block(n);\n    duck_block(n * (uint32_t)song.g[G_BPM]);','    events_block(n);\n    slicer_prepare(); /* publish the single STUT owner before the dual-core render */\n    duck_block(n * (uint32_t)song.g[G_BPM]);')
replace('firmware/src/ui_draw.c','uint16_t col = mode == SL_OFF ? C_DIM : c;\n    for (i = 0; i < 16u; i++) {','uint16_t col = sl_mode(t) == SL_OFF ? C_DIM : c;\n    for (i = 0; i < 16u; i++) {')
for p,s in edits.items(): p.write_text(s)
print('Shared STUT: 32768 -> 8192 bytes (.pool), 24576 bytes saved; single owner per render block.')
