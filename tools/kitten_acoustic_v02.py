#!/usr/bin/env python3
"""V02 only: acoustic factory kit, four sample slots + pair, version gate.
Preserve V01 flash layout and stored kit IDs 37..41; removed kits load Acoustic.
Keep one internal drum-synth template for legacy editor/backup protocol, not selectable.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def read(p): return (root/p).read_text()
def write(p,s): (root/p).write_text(s)
def rep(p,a,b):
    s=read(p)
    if s.count(a)!=1: raise RuntimeError(f'{p}: {s.count(a)} matches: {a[:80]}')
    write(p,s.replace(a,b))
def span(p,a,b,c):
    s=read(p);i=s.index(a);j=s.index(b,i);write(p,s[:i]+c+s[j:])
d='firmware/src/drums.c'
span(d,'#define DRUM_SAMPLED 5u','typedef struct {','''/* Only Acoustic and the four sample slots plus the combined kit are selectable.
 * Compact UI IDs; project records retain the original V01 IDs for USR kits. */
#define DRUM_SAMPLED 1u
#define DRUM_USR 1u
#define DRUM_PAIR (DRUM_USR + SMP_USER_SLOTS)
#define DRUM_SYN (DRUM_PAIR + 1u)
#define DRUM_KITS DRUM_SYN
static const char *const DRUM_KIT_NAMES[] = {"ACOUSTIC", "USR1", "USR2", "USR3", "USR4", "USR3+4"};
static const char *const DRUM_KIT_STYLES[] = {"STUDIO", "YOUR KIT", "YOUR KIT", "YOUR KIT", "YOUR KIT", "BIG KIT"};
_Static_assert(sizeof(DRUM_KIT_NAMES)/sizeof(DRUM_KIT_NAMES[0]) == DRUM_KITS, "kit count");
#define DRUM_DEFAULT_KIT 0u
#define DRUM_STORE_USR 37u
static int32_t drum_store_kit(int32_t k)
{
    return k >= DRUM_USR && k < DRUM_KITS ? k + DRUM_STORE_USR - DRUM_USR : 0;
}
static int32_t drum_restore_kit(int32_t k)
{
    return k >= DRUM_STORE_USR && k < DRUM_STORE_USR + 5 ? k - DRUM_STORE_USR + DRUM_USR : 0;
}

''')
span(d,'    if (kit >= DRUM_SYN) {','    if (kit >= DRUM_USR) {','')
span(d,'    } else if (kit >= DRUM_SAMPLED) {','    if (zid < 0) {','    }\n')
rep(d,'int32_t shift = kit == 1u ? (note <= 36u ? -5 : -2) : kit == 3u ? 2 : kit == 4u ? -1 : 0;','int32_t shift = 0;')
span(d,'            if (drums.kit[k] == 1u || drums.kit[k] == 4u) {','            if (drums.dk[k]) {','')
# The only table left is a legacy internal template for DSYN protocol and saved backups.
rep('tools/gen_drumkits.py','    levels = json.loads(LEVELS_FILE.read_text()) if LEVELS_FILE.exists() else {}','    global KITS\n    KITS = KITS[:1]\n    levels = json.loads(LEVELS_FILE.read_text()) if LEVELS_FILE.exists() else {}')
rep('firmware/src/drum_synth.c','static const uint8_t DSU_DEF[DSU_N] = {0, 1, 5, 12};','static const uint8_t DSU_DEF[DSU_N] = {0, 0, 0, 0};')
# Retain V01 on-disk drum kit IDs for both main records and sidecar/scene records.
p='firmware/src/project.c'
rep(p,'        pt_set(d, k, trk[j].p[k]);','        pt_set(d, k, is_drum(&trk[j]) && k == P_E0 ? drum_store_kit(trk[j].p[k]) : trk[j].p[k]);')
rep(p,'    memcpy(d->lock, trk[j].lock, sizeof trk[j].lock);','    memcpy(d->lock, trk[j].lock, sizeof trk[j].lock);\n    if (is_drum(&trk[j])) for (k=0;k<NLOCK;k++) if (d->lock[k].step < NSTEP && d->lock[k].param==P_E0) d->lock[k].val=drum_store_kit(d->lock[k].val);')
rep(p,'t->p[i] = (int16_t)clamp(pt_get(s, i), d->min, d->max);','t->p[i] = (int16_t)clamp(is_drum(t) && i == P_E0 ? drum_restore_kit(pt_get(s,i)) : pt_get(s, i), d->min, d->max);')
rep(p,'t->lock[i].val = (int16_t)clamp(l->val, d->min, d->max);','t->lock[i].val = (int16_t)clamp(is_drum(t) && id==P_E0 ? drum_restore_kit(l->val) : l->val, d->min, d->max);')
# Drop obsolete kit name lookup in the drum screen.
p='firmware/src/ui_studio.c'
span(p,'        if (kit >= DRUM_SYN) {','        te_lower(st, style, sizeof st);','')
# Editor follows the real firmware's reported kit list; update offline/mock defaults too.
p='web/editor.html';s=read(p)
a=s.index('  const KIT = E("KIT", [');b=s.index('\n',a)
s=s[:a]+'  const KIT = E("KIT", ["ACOUSTIC", "USR1", "USR2", "USR3", "USR4", "USR3+4"], 0);'+s[b:]
s=s.replace('i === TRK_DRUM ? [5, 0, 0, 0, 0, 0, 0, 0]', 'i === TRK_DRUM ? [0, 0, 0, 0, 0, 0, 0, 0]')
s=s.replace('<button role="tab" data-tab="drumsynth"', '<button style="display:none" role="tab" data-tab="drumsynth"')
s=s.replace('(LV.kitNames || []).length || 46','(LV.kitNames || []).length || 6')
write(p,s)
# Boot splash uses the existing 240 logical rows (stretched to the physical 320).
write('firmware/src/splash.c','''/* SPDX-License-Identifier: GPL-3.0-only */
UI_SMALL static void sloop_splash(void)
{
    lcd_fill(0,0,240,240,C_BLACK);
    draw_text_box(0,12,240,&FONT_L,"KITTEN FM-1",RGB(255,120,20),1);
    draw_text_box(0,37,240,&FONT_L,"V02",C_WHITE,1);
    draw_text_box(0,65,240,&FONT_S,"128 STEPS / 6 TRACKS",C_WHITE,1);
    draw_text_box(0,84,240,&FONT_S,"2 DRUM TRACKS",C_WHITE,1);
    draw_text_box(0,103,240,&FONT_S,"ACOUSTIC + USR1-4",C_WHITE,1);
    draw_text_box(0,122,240,&FONT_S,"PREVIEW / EDITOR",C_WHITE,1);
    draw_text_box(0,141,240,&FONT_S,"240x320 / NO BT",C_WHITE,1);
    draw_text_box(0,164,240,&FONT_L,"15-12-2026",RGB(255,120,20),1);
    draw_text_box(0,207,240,&FONT_S,"PULSA UN BOTON",C_WHITE,1);
}
''')
p='firmware/src/main.c'
span(p,'    {                                                   /* the logo stays 2.5 s','    lcd_fill(0, 0, 240, 240, C_BLACK);','''    {   /* Wait for a fresh panel-button press and release; feed watchdog. */
        while (fm1_in.buttons) { fm1_wdt_feed(); fm1_delay_ms(10); }
        fm1_input_edges(0);
        fm1_input_note_edges();
        while (!fm1_input_edges(0) && !fm1_in.buttons) {
            fm1_wdt_feed();
            fm1_delay_ms(10);
        }
        while (fm1_in.buttons) { fm1_wdt_feed(); fm1_delay_ms(10); }
        fm1_input_edges(0);
        fm1_input_note_edges();
    }
''')
# The old storage regression used kit 12, now deliberately removed.
# Exercise an available non-default kit instead, retaining all other assertions.
p='tests/kitten_store_test.c'
s=read(p).replace('TDRUM2->p[P_E0] = 12;', 'TDRUM2->p[P_E0] = DRUM_USR + 2u;').replace('TDRUM2->p[P_E0] == 12 &&', 'TDRUM2->p[P_E0] == DRUM_USR + 2u &&')
write(p,s)
# Keep a separate regression for project-kit mapping and sample kit list.
write('tests/acoustic_only_test.c','''#define main hostsim_main
#include <stddef.h>
#include "hostsim.c"
#undef main
#define PROJ_HOST 1
static uint32_t trk_def_engine(uint32_t i) { static const uint8_t e[NHEAVY]={0,1,3}; return i<NHEAVY?e[i]:0u; }
#include "../firmware/src/project.c"
#include <assert.h>
int main(void)
{
    host_tracks_init();
    assert(DRUM_KITS==6u && DRUM_DEFAULT_KIT==0u);
    assert(!strcmp(DRUM_KIT_NAMES[0],"ACOUSTIC"));
    assert(!strcmp(DRUM_KIT_NAMES[1],"USR1") && !strcmp(DRUM_KIT_NAMES[4],"USR4"));
    assert(!strcmp(DRUM_KIT_NAMES[5],"USR3+4"));
    assert(DS_NKITS==1u);
    for (uint32_t k=0;k<6;k++) assert(drum_restore_kit(drum_store_kit(k))==(int32_t)k);
    for (uint32_t k=1;k<37;k++) assert(drum_restore_kit(k)==0);
    static project_t p;
    TDRUM->p[P_E0]=3; proj_capture(&p);
    assert(pt_get(&p.t[PROJ_DRUM],P_E0)==39);
    TDRUM->p[P_E0]=0; proj_apply(&p,1); assert(TDRUM->p[P_E0]==3);
    TDRUM2->p[P_E0]=5; static proj_trk_t q; proj_trk_capture(&q,TRK_DRUM2);
    assert(pt_get(&q,P_E0)==41); TDRUM2->p[P_E0]=0; proj_apply_trk(&p,TRK_DRUM2,&q);
    assert(TDRUM2->p[P_E0]==5);
    puts("Acoustic + USR1..4 and pair; both drum tracks preserve V01 storage IDs PASS");
    return 0;
}
''')
print('V02 acoustic-only selection and startup gate applied')
