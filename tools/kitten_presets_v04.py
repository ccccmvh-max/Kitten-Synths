#!/usr/bin/env python3
"""V04 UI-only fix, applied after V03 recorded sample bank generation."""
from pathlib import Path
import sys
import re
root=Path(sys.argv[1])

def replace(s,a,b):
    if s.count(a)!=1: raise RuntimeError(f'expected exactly one: {a[:110]} (got {s.count(a)})')
    return s.replace(a,b,1)

def edit(path,fn):
    p=root/path
    p.write_text(fn(p.read_text()))

# Stable legacy IDs, including old favourite and MIDI slots, are unchanged.
RENAMES={'DEEP BASS':'CONTRABASS','DUSTY PNO':'SOFT PNO','LOFI KEYS':'WARM PNO',
         'LOFI FLUTE':'CELLO','VIBES':'SOLO VIOLIN','HORN STAB':'VIOLA',
         'STRING STB':'ORCH STRGS','SCRATCH':'ELECT BASS','GM KIT':'ACOUSTIC KIT'}

GROUP=r'''
/* V04: the visual list is independent of the stored BANK IDs. Within each
 * engine use the native preset order; LITE only sees engines it supports. */
static const uint8_t BROWSE_ENGINES[] = {0, 1, ENGI_MUUG, ENGI_SAMPLE, 2, 3, 5, 6, 7, 8,
    ENGI_FM6, ENGI_PHYS, ENGI_NOISE,
#if FELUCCA_SLICE
    ENGI_SLICE,
#endif
};
_Static_assert(sizeof BROWSE_ENGINES == NENGINES, "all browse engines");
_Static_assert(NBANK <= 256u, "browse ID storage");
static uint8_t bank_order[NBANK], bank_lite_order[NBANK];
static uint16_t bank_lite_count;
UI_SMALL static uint32_t browse_count(void)
{
    return trk_index(TSEL) == NHEAVY ? bank_lite_count : NBANK;
}
UI_SMALL static const uint8_t *browse_order(void)
{
    return trk_index(TSEL) == NHEAVY ? bank_lite_order : bank_order;
}
UI_SMALL static uint32_t browse_legacy(uint32_t n)
{
    uint32_t c = browse_count();
    return n < c ? browse_order()[n] : NBANK + n - c;
}
UI_SMALL static uint32_t browse_rank(uint32_t legacy)
{
    uint32_t n, c = browse_count();
    const uint8_t *o = browse_order();
    if (legacy >= NBANK) return c + legacy - NBANK;
    for (n = 0; n < c; n++) if (o[n] == legacy) return n;
    return 0;
}
UI_SMALL static void browse_engine(int32_t steps)
{
    uint32_t i, n, e;
    for (i = 0; i < NENGINES && BROWSE_ENGINES[i] != TSEL->eng_req; i++) ;
    for (n = 0; n < NENGINES; n++) {
        i = (i + (steps > 0 ? 1u : NENGINES - 1u)) % NENGINES;
        e = BROWSE_ENGINES[i];
        if (eng_allowed(trk_index(TSEL), e)) { select_engine(e); return; }
    }
}
/* Manual SET edits must not claim to be the original factory preset. The
 * project still stores its original preset ID and edited parameter values. */
UI_SMALL static const char *factory_sound_name(const track_t *t)
{
    const engine_t *e = ENGINES[t->eng_req % NENGINES];
    uint32_t k, pi;
    int32_t set;
    if (!e->npresets) return e->name;
    pi = t->preset % e->npresets;
    if (t->eng_req != ENGI_SAMPLE || (set = t->p[P_E0]) == e->presets[pi].e[0])
        return e->presets[pi].name;
    for (k = 0; k < e->npresets; k++)
        if (e->presets[k].e[0] == set) return e->presets[k].name;
    return set >= 0 && (uint32_t)set < SMP_NALL ? SMP_ALL_NAMES[set] : e->name;
}
'''

def ui(s):
    for old,new in RENAMES.items():
        s,count=re.subn(r'(\{BK_\w+, 4, ")'+re.escape(old)+r'("\})',lambda m:m[1]+new+m[2],s)
        if count!=1: raise RuntimeError(f'old sample BANK entry {old}: {count}')
    s=replace(s,'static uint8_t bank_ready;','static uint8_t bank_ready;\n'+GROUP)
    s=replace(s,'    bank_ready = 1;',r'''    {
        uint32_t pos = 0, g, e;
        bank_lite_count = 0;
        for (g = 0; g < NENGINES; g++) {
            e = BROWSE_ENGINES[g];
            for (k = 0; k < ENGINES[e]->npresets; k++)
                for (i = 0; i < NBANK; i++)
                    if (BANK[i].e == e && bank_pi[i] == k) {
                        bank_order[pos++] = (uint8_t)i;
                        if (eng_allowed(NHEAVY, e)) bank_lite_order[bank_lite_count++] = (uint8_t)i;
                    }
        }
        /* The host test rejects unresolved entries. Keep a safe total even if a future table is edited. */
        for (i = 0; i < NBANK; i++) if (bank_pi[i] == 0xFF) {
            bank_order[pos++] = (uint8_t)i;
            if (eng_allowed(NHEAVY, BANK[i].e)) bank_lite_order[bank_lite_count++] = (uint8_t)i;
        }
    }
    bank_ready = 1;''')
    # Remove obsolete tag strings; keep the BANK kind enum/field to minimize patch scope.
    s=replace(s,'static const char *const BANK_KIND[] = {"BASS", "KEYS", "ORGN", "PAD", "LEAD", "PLCK", "STAB", "FX"};\n','')
    s=replace(s,'UI_SMALL static const char *base_kind(uint32_t n) { return n < NBANK ? BANK_KIND[BANK[n].kind] : "USER"; }',
        'UI_SMALL static const char *base_kind(uint32_t n) { return n < NBANK ? ENGINES[BANK[n].e]->name : "USER"; }')
    s=replace(s,'} else if (f < NBANK) {\n            b[n++] = f;', '} else if (f < NBANK && eng_allowed(trk_index(TSEL), BANK[f].e)) {\n            b[n++] = f;')
    s=replace(s,'    *total += nf;\n    if (fav_at >= 0 && (uint32_t)fav_at < nf && b[fav_at] == cur)\n        return (uint32_t)fav_at;\n    return nf + cur;',
        '    *total = browse_count() + up_count() + nf;\n    if (fav_at >= 0 && (uint32_t)fav_at < nf && b[fav_at] == cur)\n        return (uint32_t)fav_at;\n    return nf + browse_rank(cur);')
    # Calls can occur before base_pos (e.g. direct preset_go); initialize the order first.
    s=replace(s,'    return base_at(n < nf ? b[n] : n - nf, k);','    if (!bank_ready) bank_resolve();\n    return base_at(n < nf ? b[n] : browse_legacy(n - nf), k);')
    s=replace(s,'    return n < nf ? "FAV" : base_kind(n - nf);','    if (!bank_ready) bank_resolve();\n    return n < nf ? "FAV" : base_kind(browse_legacy(n - nf));')
    return s

def draw(s):
    s=replace(s,'char tag[5], nm[13];','char tag[10], nm[13];')
    s=replace(s,'cv_text(54, y, &FONT_S, nm, sel ? C_WHITE : C_GRAY);','cv_text(100, y, &FONT_S, nm, sel ? C_WHITE : C_GRAY);')
    s=replace(s,'str_cpy(b, e->presets[t->preset % e->npresets].name, 13);','str_cpy(b, factory_sound_name(t), 13);')
    s=replace(s,'str_cpy(pn, e->presets[TSEL->preset % e->npresets].name, sizeof pn);','str_cpy(pn, factory_sound_name(t), sizeof pn);')
    return s

edit('firmware/src/ui.c',ui)
edit('firmware/src/ui_draw.c',draw)
edit('firmware/src/ui_input.c',lambda s:replace(s,'select_engine((TSEL->eng_req + (steps > 0 ? 1u : NENGINES - 1u)) % NENGINES);','browse_engine(steps);'))
edit('firmware/src/splash.c',lambda s:replace(s,'"V03 ORQUESTA"','"V04 PRESETS"'))

def editor(s):
    s=replace(s,'<title>Kitten Synths Editor</title>','<title>Kitten FM-1 V04 Presets Editor</title>')
    s=replace(s,'function buildUI() {', '''// Only display order changes: the actual USB engine and preset IDs stay the same.
function kittenEngineOrder() {
  const order = ["ANALOG", "DIGITAL", "MUUG", "SAMPLE", "PHASE", "LOFI", "VOICE", "TRIO", "WHEEL", "GRAIN", "FM6", "PHYS", "NOISE", "SLICE"];
  const rank = n => { const r = order.indexOf(n); return r < 0 ? order.length : r; };
  return dev.info.engines.map((_, i) => i).sort((a,b) => rank(dev.info.engines[a])-rank(dev.info.engines[b]) || a-b);
}
function buildUI() {''')
    s=replace(s,'dev.info.engines.map((n, i) => el("option", { value: i, text: n }))','kittenEngineOrder().map(i => el("option", { value: i, text: dev.info.engines[i] }))')
    s=replace(s,'...dev.names.map((names, e) => el("optgroup", { label: dev.info.engines[e] },\n      ...(names || []).map','...kittenEngineOrder().map(e => el("optgroup", { label: dev.info.engines[e] },\n      ...(dev.names[e] || []).map')
    return s
edit('web/editor.html',editor)
