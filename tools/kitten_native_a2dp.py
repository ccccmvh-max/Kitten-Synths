#!/usr/bin/env python3
"""Experimental native A2DP backport from Optimist's classic Felucca build.
This is a compiler experiment, not permission to flash a device.
"""
from pathlib import Path
import shutil
import sys

dst, upstream = map(Path, sys.argv[1:3])
src = dst / "firmware/src"
hal = dst / "firmware/hal"
orig = upstream / "firmware"
def edit(p, old, new, n=1):
    s=p.read_text()
    if s.count(old)!=n:
        raise RuntimeError(f"{p}: expected {n} occurrences of {old!r}, found {s.count(old)}")
    p.write_text(s.replace(old,new))

# Native, non-fm1-base radio implementation with real SBC and SSP.
# Keep the original copyright notices and upstream license files.
for name in ("bt", "ble"):
    shutil.copytree(orig/"src"/name, src/name, dirs_exist_ok=True)
for name in ("fm1_ble.h","fm1_ble_rf.h","fm1_bredr.h","ble_rf_tables_v15.h"):
    shutil.copy2(orig/"hal"/name, hal/name)
shutil.copy2(orig/"src/io/console_parse.h", src/"bt/console_parse.h")
gen=dst/"build/gen"
gen.mkdir(parents=True,exist_ok=True)
shutil.copy2(hal/"ble_rf_tables_v15.h",gen/"ble_rf_tables.h")

# Preserve stock RF calibration and the classic BT address. The Dec 8 Kitten
# exact source used E7000..F9FFF for USR4, overlapping stock V15's VM/BTIF.
# Reserve E7000..E9FFF, retain USR4 at EA000..F9FFF (64 KiB, not 76).
# No RF trim is fabricated; the upstream CRC-checked reader still fails closed.
flash = hal / "fm1_flash.h"
# Match the numeric definitions rather than their comments (which vary by patch).
import re
def define_value(p, name, old, new):
    data = p.read_text()
    pattern = r"(?m)^(#define[ \t]+" + re.escape(name) + r"[ \t]+)" + re.escape(old) + r"(?=[ \t/\r\n]|$)"
    data, count = re.subn(pattern, lambda m: m.group(1) + new, data)
    if count != 1:
        raise RuntimeError(f"{p}: unexpected {name} definition")
    p.write_text(data)
define_value(flash, "FL_USR4_LO", "0x000E7000u", "0x000EA000u")
define_value(flash, "FL_USR4_HI", "0x000FA000u", "0x000FA000u")
# Defense in depth: reject even an accidental future write spanning RF sectors,
# including from the loader, but leave the SPI read path unrestricted.
edit(flash, 'typedef struct { uint32_t sfc_con, spi_con; } fl_saved_t;',
     '''#define FL_RF_SAFE(off, n) ((uint32_t)(off) >= 0x000EA000u || \\
    ((uint32_t)(off) <= 0x000E7000u && (uint32_t)(n) <= 0x000E7000u - (uint32_t)(off)))
typedef struct { uint32_t sfc_con, spi_con; } fl_saved_t;''')
edit(flash, 'if (!FL_RANGE_OK(off, 0x1000u) || (off & 0xFFFu))',
     'if (!FL_RANGE_OK(off, 0x1000u) || !FL_RF_SAFE(off, 0x1000u) || (off & 0xFFFu))')
edit(flash, 'if (!FL_RANGE_OK(off, n) ||',
     'if (!FL_RANGE_OK(off, n) || !FL_RF_SAFE(off, n) ||')
sample = src / "eng_sample.c"
define_value(sample, "SMP_USER4_BASE", "0xE7000u", "0xEA000u")
edit(sample, '(k) == 3u ? SMP_USER_SIZE - 0x1000u : SMP_USER_SIZE)',
     '(k) == 3u ? (64u * 1024u) : SMP_USER_SIZE)')
edit(sample, '#define SMP_USER_DATA 512u',
     '''_Static_assert(SMP_USER_OFF(3u) == 0xEA000u && SMP_USER_LEN(3u) == (64u * 1024u) &&
    SMP_USER_OFF(3u) + SMP_USER_LEN(3u) == 0xFA000u, "USR4 must not overlap RF or Kitten storage");
#define SMP_USER_DATA 512u''')
loader = dst / "firmware/loader/ldr_core.c"
edit(loader, '        uint8_t r[80];\n        if (ldr_fread(s - 0x100u, r, 80))',
     '        uint8_t r[80];\n        if (s > 0xE7000u && s <= 0xEA000u) continue; /* RF VM and BTIF */\n        if (ldr_fread(s - 0x100u, r, 80))')
# Keep the existing host layout test aligned with the actual new bounds.
test = dst / "tests/userkit_test.c"
edit(test, 'SMP_USER_OFF(3u) == 0xE7000u', 'SMP_USER_OFF(3u) == 0xEA000u')
edit(test, 'FL_STORE_OK(0xE7000u, 0x13000u) && !FL_STORE_OK(0xE7000u, 0x13001u)',
     'FL_STORE_OK(0xEA000u, (64u * 1024u)) && !FL_STORE_OK(0xEA000u, (64u * 1024u + 1u)) && !FL_STORE_OK(0xE8000u, 0x1000u) && !FL_STORE_OK(0xE9000u, 0x1000u)')
edit(test, 'USR4: 0xE7000..0xF9FFF (2.8-kitten: 76 KiB)', 'USR4: 0xEA000..0xF9FFF (64 KiB, RF protected)')
print("RF VM/BTIF reserved; USR4 now 64 KiB; existing trims must be recovered from this unit if absent.")

# The previous hardware test streamed to AirPods with 2ND CORE OFF.
# Optimist documents that halting and restarting CPU1 after boot often fails.
# Instead warm up the RF front end before Kitten starts CPU1 or the audio ISR.
# Refuse a first RF start under a live CPU1, including after bootguard recovery.
inq = src / "bt/bt_inq.c"
edit(inq, 'BTI_LATCH_HUNG = 0xE2 };',
     'BTI_LATCH_HUNG = 0xE2, BTI_NEED_BOOT = 0xE3 };')
edit(inq, '    if (!ble_vm_scan(bti_vm_rd, 0, &info, &t, 0, 0)) {',
     '''    if (cpu1_on()) {
        if (bti_st.phase != BTI_NO_TRIMS) bti_st.phase = BTI_NEED_BOOT;
        return 0;
    }
    if (!ble_vm_scan(bti_vm_rd, 0, &info, &t, 0, 0)) {''')
# Keep the old interrupt controller implementation except the missing hold helper.
irq=hal/"fm1_irq.h"
if "fm1_irq_hold(" not in irq.read_text():
    edit(irq,"static void fm1_irq_enable_all(void)",'''static inline void fm1_irq_hold(uint32_t n, int hold)
{
    uint32_t bit = 1u << ((n & 7u) * 4u);
    if (hold) {
        FM1_ICFG(n) &= ~bit;
        __asm__ volatile("csync" ::: "memory");
    } else {
        FM1_ICFG(n) |= bit;
    }
}

static void fm1_irq_enable_all(void)''')

# Force audio-only native backend. Do not remove USB MIDI/SysEx (editor).
f=src/"felucca.c"
edit(f,'#include "core.h"','''#include "core.h"
#ifdef KITTEN_NATIVE_BT
#define FELUCCA_BT_AUDIO 1
#define FELUCCA_BT_DIAG 0
#define FELUCCA_BT_AFH 1
#define FELUCCA_BLE 0
#define FELUCCA_DUAL 0
#ifndef IN_POOL
#define IN_POOL __attribute__((section(".pool")))
#endif
#include "bt/bt_audio.h"
int bt_audio_feed(const int32_t *q15_pcm, uint32_t n);
#endif''')
edit(f,'#include "main.c"','''#ifdef KITTEN_NATIVE_BT
#if !FELUCCA_CDC
static inline void con_puts(const char *s) {(void)s;}
static inline void con_putc(char c) {(void)c;}
static inline void con_dec(int32_t v) {(void)v;}
static inline void con_hex(uint32_t v,uint32_t d) {(void)v;(void)d;}
#include "bt/console_parse.h"
#endif
#include "bt/bt_inq.c"
static int kb_radio_no_trims(void) { return bti_st.phase==BTI_NO_TRIMS; }
static int kb_radio_need_boot(void) { return bti_st.phase==BTI_NEED_BOOT; }
static void kb_radio_stop(void) { bti_run_stop(); }
#endif
#include "main.c"''')
# The native backend receives Q15, not the shifted 24-bit DAC samples.
# Keep visualisation unchanged and mute only the physical output when streaming.
p=src/"audio.c"
edit(p,"    for (i = 0; i < n; i++) {",'''#ifdef KITTEN_NATIVE_BT
    int bt_stream = bt_audio_feed(out, n);
    if (bt_stream)
        for (i = 0; i < n * 2u; ++i) out[i] = 0;
#endif
    for (i = 0; i < n; i++) {''')
p=src/"main.c"
edit(p,"    cpu1_boot();",'''#ifdef KITTEN_NATIVE_BT
    /* First RF start is receive-only setup, not an inquiry or connection.
     * Skip it after a failed boot; OFF keeps the proven lazy radio path.
     * No trim data is written and no CPU1 hold/restart is attempted. */
    if (!cpu1_off && !bootguard.failed) {
        fm1_wdt_feed();
        (void)bti_radio_up();
        fm1_wdt_feed();
    }
#endif
    cpu1_boot();''')
edit(p,"    timer5_start();",'''#ifdef KITTEN_NATIVE_BT
    bti_attach();
#endif
    timer5_start();''')
edit(p,"        usb_retry(fm1_ms);",'''        usb_retry(fm1_ms);
#ifdef KITTEN_NATIVE_BT
        bti_poll();
        (void)bta_rejoin();
#endif''')
# Use the native driver's functions, not a fake fm1-base API.
(src/"kitten_native_bt_menu.h").write_text('''/* Experimental native A2DP UI bridge. Pairing keys remain in RAM for now. */
static int kb_radio_no_trims(void);
static int kb_radio_need_boot(void);
static void kb_radio_stop(void);
static unsigned kb_index;
static unsigned kb_scan_error;
static uint32_t kb_scan_at;
static const char *kb_name(void) {
    if (!bta.n) return bta.have_last ? bta.last_name : "NONE";
    if (kb_index>=bta.n) kb_index=0;
    return bta_dev_name(kb_index);
}
static const char *kb_status(void) {
    if (bta_state()==BTA_S_SCANNING && fm1_ms-kb_scan_at>15000u) { kb_radio_stop(); kb_scan_error=3; }
    if (kb_scan_error) return kb_scan_error==1 ? "NO RF TRIMS" : kb_scan_error==2 ? "SCAN START ERR" : kb_scan_error==4 ? "REBOOT BT" : "RADIO TIMEOUT";
    switch (bta_state()) {
    case BTA_S_OFF: return "OFF";
    case BTA_S_SCANNING: return "SCANNING";
    case BTA_S_FOUND: return "FOUND";
    case BTA_S_NONE: return "NO DEVICES";
    case BTA_S_PAGING: return "CONNECTING";
    case BTA_S_LINKED: case BTA_S_SETUP: return "PAIRING";
    case BTA_S_STREAMING: return "CONNECTED";
    case BTA_S_REFUSED: return "REFUSED";
    case BTA_S_NO_LAST: return "NO DEVICE";
    case BTA_S_FAILED: return "FAILED";
    default: return "READY";
    }
}
static uint32_t kb_sig(void) {
    uint32_t sig=bta_state()+37u*bta.mode+131u*bta.n+257u*kb_index+521u*kb_scan_error;
    const char *s=kb_name();
    while(*s) sig=sig*33u+(unsigned char)*s++;
    return sig;
}
static void kb_set(unsigned row,int32_t s) {
    unsigned state=bta_state();
    int busy=state>=BTA_S_PAGING && state<=BTA_S_STREAMING;
    if (row==0) {
        int on=s>0?1:s<0?0:bta.mode==BTA_OFF;
        kb_scan_error=0;
        if (on && bta.mode==BTA_OFF) bta_start(BTA_MAN);
        else if (!on && bta.mode!=BTA_OFF) bta_stop();
        return;
    }
    if (bta.mode==BTA_OFF) return;
    if (row==1) {
        if(bta.n) kb_index=(kb_index+(s<0?bta.n-1u:1u))%bta.n;
    } else if (row==2 && !busy) {
        if(state==BTA_S_SCANNING) { if(s<=0) bta_scan(0); }
        else if(s>=0) {
            kb_index=0; kb_scan_error=0; bta_scan(1); kb_scan_at=fm1_ms;
            if (bta_state()!=BTA_S_SCANNING) kb_scan_error=kb_radio_no_trims() ? 1 : kb_radio_need_boot() ? 4 : 2;
        }
    } else if(row==3) {
        if(busy) { if(s<=0) bta_hangup(); }
        else if(s>=0 && state!=BTA_S_SCANNING) {
            if(bta.n && kb_index<bta.n) bta_pick(kb_index);
            else if(bta.have_last) (void)bta_page(bta.last);
        }
    }
}
''')
p=src/"ui_menu.c"
edit(p,"MI_ABOUT, MI_COUNT",'''MI_ABOUT,
#ifdef KITTEN_NATIVE_BT
       MI_BT_ON, MI_BT_DEV, MI_BT_SCAN, MI_BT_LINK,
#endif
       MI_COUNT''')
edit(p,'"ABOUT"};', '''"ABOUT"
#ifdef KITTEN_NATIVE_BT
, "BLUETOOTH", "DEVICE", "SCAN", "CONNECT"
#endif
};''')
edit(p,"MS_SYSTEM, MS_COUNT",'''MS_SYSTEM,
#ifdef KITTEN_NATIVE_BT
MS_BT,
#endif
MS_COUNT''')
edit(p,'"SEQ", "SYSTEM"};', '''"SEQ", "SYSTEM"
#ifdef KITTEN_NATIVE_BT
, "BT AUDIO"
#endif
};''')
edit(p,"MI_ADV, MI_CPU1, MI_COUNT",'''MI_ADV, MI_CPU1,
#ifdef KITTEN_NATIVE_BT
MI_BT_ON,
#endif
MI_COUNT''')
edit(p,"UI_SMALL static int mi_cpu1_have",'''#ifdef KITTEN_NATIVE_BT
#include "kitten_native_bt_menu.h"
#endif
UI_SMALL static int mi_cpu1_have''')
edit(p,"    *c = C_HI;\n    switch (i) {",'''    *c = C_HI;
    switch (i) {
#ifdef KITTEN_NATIVE_BT
    case MI_BT_ON: return bta.mode ? "ON" : "OFF";
    case MI_BT_DEV: return bta.mode ? kb_name() : "OFF";
    case MI_BT_SCAN: return bta_state()==BTA_S_SCANNING ? "SCANNING" : "OCT+ SCAN";
    case MI_BT_LINK: return kb_status();
#endif''')
edit(p,"    if (!ui.force && sig == ui.menu_sig)",'''#ifdef KITTEN_NATIVE_BT
    if (sec==MS_BT) { (void)kb_status(); sig ^= kb_sig(); }
#endif
    if (!ui.force && sig == ui.menu_sig)''')
edit(p,"                int32_t w = text_w(&FONT_S, MS_NAME[i]);",'''#ifdef KITTEN_NATIVE_BT
                static const char *const bt_tabs[MS_COUNT]={"SCR","LIGHT","AUD","SEQ","SYS","BT"};
                const char *tab=bt_tabs[i];
#else
                const char *tab=MS_NAME[i];
#endif
                int32_t w = text_w(&FONT_S, tab);''')
edit(p,"cv_text(x, 4, &FONT_S, MS_NAME[i], i == sec ? C_WHITE : C_DIM);","cv_text(x, 4, &FONT_S, tab, i == sec ? C_WHITE : C_DIM);")
edit(p,"UI_SMALL static void mi_set(uint32_t i, int32_t s)\n{\n    switch (i) {",'''UI_SMALL static void mi_set(uint32_t i, int32_t s)
{
    switch (i) {
#ifdef KITTEN_NATIVE_BT
    case MI_BT_ON: case MI_BT_DEV: case MI_BT_SCAN: case MI_BT_LINK:
        kb_set(i-MI_BT_ON,s); ui.force=1; break;
#endif''')
p=dst/"tools/build.py"
edit(p,'    flags = [*CFLAGS, "-Ifirmware/hal", "-Ifirmware/src", "-Ibuild/gen"]',
'''    flags = [*CFLAGS, "-Ifirmware/hal", "-Ifirmware/src", "-Ibuild/gen"]
    flags.append("-DKITTEN_NATIVE_BT=1")''')
# Exact Kitten has 12,560 B unused data RAM but only 3,240 B spare POOL.
# Relocate the ordinary CPU-accessed 8 KiB recording buffer into zeroed BSS.
# No change to its length, sample rate, contents, DSP or radio queues.
edit(src/"slicer.c",'static int16_t sl_buf[SL_LEN] __attribute__((section(".pool")));',
     'static int16_t sl_buf[SL_LEN] __attribute__((aligned(4)));')
print("Native Optimist A2DP/SSP/SBC integrated; full-size shared STUT moved from POOL to BSS.")

# V02 step 1: lift ANALOG only by 20% before the track mixer. Keep the
# existing master limiter and the RF/flash layout untouched in this candidate.
# Check the exact reconstructed source, not an assumed substitute.
analog = src / "eng_analog.c"
edit(analog, '        out[i] += mulq15(mulq15(s, amp_at(m, i)), VOICE_FS) << 1;',
     '''        int32_t analog_out = mulq15(mulq15(s, amp_at(m, i)), VOICE_FS) * 2;
        out[i] += analog_out + analog_out / 5;''')
print("V02 incremental: ANALOG +20% before track mixer; master limiter unchanged.")
# Record the exact sample layout and CPU1/mixer hooks for the next V02 changes.
# No flash writes, no relocation until firmware and editor agree on slot mapping.
for label, file, pattern in (
    ("sample layout", src / "eng_sample.c", r"^#define SMP_USER"),
    ("flash layout", hal / "fm1_flash.h", r"^#define FL_(DATA|USR|GLOB|FM6|OTA|RF)"),
    ("mix dynamics", src / "fx.c", r"G_DUCK|duck_block|cpu1_run|cpu1_wait|limiter"),
):
    print("V02 diagnostics:", label)
    for line in file.read_text().splitlines():
        if re.search(pattern, line):
            print(line)

# V02 step 2: try full-length LITE and DRUM2 scenes with the original
# 8 KiB STUT buffer in POOL. The last build has 11,432 B spare POOL
# and 4,352 B spare BSS. Restoring 128 adds 10,560 B to BSS, while
# moving the unchanged STUT buffer back saves 8,192 B. The target
# linker's independent bounds checks must still pass.
import os
import subprocess
steps = int(os.environ.get("KITTEN_SHORT_STEPS", "64"))
if steps not in (32, 64, 128):
    raise RuntimeError("unsupported short track length")
edit(src/"core.h", "#define KIT_SHORT_STEPS 32u", "#define KIT_SHORT_STEPS %du" % steps)
# At 64 steps keep STUT in BSS; the 128-step trial failed the 8 KiB pool reserve.
if steps == 128:
    edit(src/"slicer.c", 'static int16_t sl_buf[SL_LEN] __attribute__((aligned(4)));',
         'static int16_t sl_buf[SL_LEN] __attribute__((section(".pool")));')
# The original host test exercises the 32-step boundary. Make its
# expectations match the actual selected length, preserving the checks
# for all four scenes, locks, microtiming, drum data and song recall.
p = dst/"tests/scene32_test.c"
edit(p, "? 32u : 128u", "? KIT_SHORT_STEPS : 128u")
edit(p, "t->p[P_SLEN]==32 && TDRUM2->p[P_SLEN]==32",
     "t->p[P_SLEN]==KIT_SHORT_STEPS && TDRUM2->p[P_SLEN]==KIT_SHORT_STEPS")
edit(p, "assert(t->step[127].n==0 && t->step[127].time==ST_REST);",
     "assert(KIT_SHORT_STEPS==128u ? t->step[127].n==1 && t->step[127].time==ST_NOTE : t->step[127].n==0 && t->step[127].time==ST_REST);")
edit(p, "t->lock[1].step==LOCK_FREE", "t->lock[1].step==(KIT_SHORT_STEPS==128u ? 127u : LOCK_FREE)")
edit(p, "full.p[P_SLEN]==32 && full.step[31].note[0]==62 && full.step[127].time==ST_REST",
     "full.p[P_SLEN]==KIT_SHORT_STEPS && full.step[31].note[0]==62 && full.step[127].time==(KIT_SHORT_STEPS==128u ? ST_NOTE : ST_REST)")
edit(p, "        t->step[127]=t->step[31];",
     "        t->step[KIT_SHORT_STEPS-1u]=t->step[31];\n        t->step[127]=t->step[31];")
edit(p, "        assert(t->step[31].n==1 && t->step[31].note[0]==60+s);",
     "        assert(t->step[31].n==1 && t->step[31].note[0]==60+s);\n        assert(t->step[KIT_SHORT_STEPS-1u].n==1 && t->step[KIT_SHORT_STEPS-1u].note[0]==60+s);")
subprocess.run(["cc","-O2","-w","-Ibuild/gen","-Ifirmware/src","-o","build/scene_v02_test","tests/scene32_test.c","-lm"], cwd=dst, check=True)
subprocess.run(["./build/scene_v02_test"], cwd=dst, check=True)
print("V02: scene and song host regression passed at %d steps; target RAM check still required." % steps)

# Extend the early RF warmup to the BR/EDR and LE baseband, which the
# earlier build initialized lazily on the first scan under a running CPU1.
# No runtime halt/restart of CPU1; leave the existing one-core lazy path.
p = src/"main.c"
edit(p, "        (void)bti_radio_up();",
     """        bti_attach();
        if (bti_radio_up()) {
            bti_defaults();
            bti_bredr_up();
            if (bti.o_ble) bti_le_up();
            fm1_br_irqs_hold(1);
        }""")
# Attach only once in the two-core path; still attach for the lazy path.
edit(p, "    bti_attach();\n#endif\n    timer5_start();",
     "    if (cpu1_off || bootguard.failed) bti_attach();\n#endif\n    timer5_start();")
print("V02: experimental early RF/BR/LE initialization before CPU1; hardware test required.")
