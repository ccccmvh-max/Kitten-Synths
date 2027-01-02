from pathlib import Path
import re
src=Path('sloop/firmware/src')
tools=Path('tools')
def edit(f,a,b,n=1):
    p=src/f;s=p.read_text()
    assert s.count(a)==n,(f,a[:120],s.count(a))
    p.write_text(s.replace(a,b))
def fnedit(f,start,end,a,b):
    p=src/f;s=p.read_text();i=s.index(start);j=s.index(end,i+1);v=s[i:j]
    assert v.count(a)==1,(f,start,a,v.count(a))
    p.write_text(s[:i]+v.replace(a,b)+s[j:])
edit('sdprobe19_fat.h','static uint32_t sd25_lba;','static uint32_t sd25_lba,sd25_sectors;')
edit('sdprobe19_fat.h','sd25_lba=0;','sd25_lba=sd25_sectors=0;')
edit('sdprobe19_fat.h','(sd25_mode?"PROJECTSK25":"PRESETS K23")','(sd25_mode==2?"PROJECTSK26":sd25_mode?"PROJECTSK25":"PRESETS K23")')
edit('sdprobe19_fat.h','if(read_size!=48u*512u','uint32_t sectors=sd25_mode==2?256u:48u;\n        if(read_size!=sectors*512u')
edit('sdprobe19_fat.h','(48u+spc-1u)/spc','(sectors+spc-1u)/spc')
edit('sdprobe19_fat.h','sd25_lba=data_lba+(read_cl-2u)*spc;','sd25_lba=data_lba+(read_cl-2u)*spc;sd25_sectors=sectors;')
edit('sd25_write.h','lba-sd25_lba>=48u','lba-sd25_lba>=sd25_sectors')
# Use K26 as whole-project file. K25 remains untouched on the card.
edit('project.c','static void sd25_project(int save);','static uint8_t sd26_session;\nUI_SMALL static void sd26_project(int save);')
edit('project.c','sd25_project(1);','sd26_project(1);')
edit('project.c','sd25_project(0);','sd26_project(0);')
edit('project.c','    scene_extra_capture(slot);','    scene_extra_capture(slot);\n    if(sd26_session){ui_message("SD RAM SECTION");return;}')
edit('project.c','if (flash_ok && st_save(OBJ_PROJECT0 + slot','if (flash_ok && !sd26_session && st_save(OBJ_PROJECT0 + slot')
edit('project.c','if (flash_ok && !proj_ok(p))','if (flash_ok && !sd26_session && !proj_ok(p))')
fnedit('project.c','UI_SMALL static void project_load','/* ---- the working project','    project_apply(p);','    project_apply(p);\n    if(sd26_session){fm1_irq_off();scene_extra_apply(slot,p);fm1_irq_on();ui_message("SD RAM LOADED");return;}')
fnedit('project.c','UI_SMALL static void autosave_tick','static uint8_t drch_seed','if (!flash_ok ||','if (sd26_session || !flash_ok ||')
fnedit('project.c','UI_SMALL static void settings_save','/* ---- backup restore','persist_fill(&p);','persist_fill(&p);\n    if(sd26_session)p.arrangement=persist_saved.arrangement;')
fnedit('project.c','UI_SMALL static void arrangement_save','/* ---- live sections','    settings_save();','    if(sd26_session){ui_message("SAVE SD PROJECT");return;}\n    settings_save();')
fnedit('project.c','UI_SMALL static void sections_write','UI_SMALL static void persist_flush_now','if (flash_ok)','if (flash_ok && !sd26_session)')
fnedit('project.c','UI_SMALL static void sections_write','UI_SMALL static void persist_flush_now','if (!flash_ok)','if (!flash_ok || sd26_session)')
fnedit('project.c','UI_SMALL static void sections_write','UI_SMALL static void persist_flush_now','        sec_dirty = 0;','        {sec_dirty = 0;scene_extra_dirty=0;}')
edit('project.c','if (flash_ok && !arrangement_clock.running)','if (flash_ok && !sd26_session && !arrangement_clock.running)')
# Keep shared record types, discard original single-pattern command.
p=src/'sd25_project.h';s=p.read_text();p.write_text(s[:s.index('static void sd25_project')]+ '#include "sd26_project.h"\n')
for f in ['sd26_project.h','sd26_group.h']:
    (src/f).write_bytes((tools/f).read_bytes())
# Minimize graphics, not sound generation.
for f in ['ui_vis.c','sd25_store.h','sd25_write.h']:
    p=src/f;s=p.read_text();s=re.sub(r'(?m)^static (void|int|int32_t|uint32_t|uint16_t) (\w+\()',r'UI_SMALL static \1 \2',s);p.write_text(s)
