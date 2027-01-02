from pathlib import Path
src=Path('sloop/firmware/src')
def edit(f,a,b,n=1):
    p=src/f;s=p.read_text()
    assert s.count(a)==n,(f,a[:120],s.count(a))
    p.write_text(s.replace(a,b))
# SD1 is exactly V26's existing PROJECTS.K26. SD2..SD9 use PROJECT2.K26 ...
# PROJECT9.K26. Keep the existing extent validation and atomic record format.
edit('sdprobe19_fat.h','e[i]==(sd25_mode==2?"PROJECTSK26":sd25_mode?"PROJECTSK25":"PRESETS K23")[i]',
     'e[i]==(sd25_mode>2 && i==7 ? (uint8_t)(\'0\'+sd25_mode-1) : (sd25_mode>=2?"PROJECTSK26":sd25_mode?"PROJECTSK25":"PRESETS K23")[i])')
edit('sdprobe19_fat.h','sd25_mode==2?256u:48u','sd25_mode>=2?256u:48u')
edit('params.c','    "SD",','    "SD1", "SD2", "SD3", "SD4", "SD5", "SD6", "SD7", "SD8", "SD9",')
edit('params.c','#ifdef SDPROBE19_TARGET\n    5,\n#else\n    4,','#ifdef SDPROBE19_TARGET\n    13,\n#else\n    4,')
# Keep a single dynamic external row so all text fits the five-row graph.
p=src/'ui_draw.c';s=p.read_text();a=s.index('UI_SMALL static void graph_slots(');b=s.index('\n}',a);v=s[a:b]
assert "if(i==4u){b[0]='S';b[1]='D';b[2]=0;}" in v
v=v.replace("if(i==4u){b[0]='S';b[1]='D';b[2]=0;}",
    "if(i==4u){sel=song.g[G_SLOT]>=5;b[0]='S';b[1]='D';b[2]=(char)('0'+(sel?song.g[G_SLOT]-4:1));b[3]=0;}")
v=v.replace('8 + (int32_t)i * 26','8 + (int32_t)i * 23')
# The SD row's label is 3 chars wide; give the state text extra room.
v=v.replace('cv_text(40, y,','cv_text(46, y,')
p.write_text(s[:a]+v+s[b:])
edit('project.c','UI_SMALL static void sd26_project(int save);','UI_SMALL static void sd26_project(int save,uint32_t bank);')
edit('project.c','if(slot==4u){sd26_project(1);return;}','if(slot>=4u){if(slot<13u)sd26_project(1,slot);return;}')
edit('project.c','if(slot==4u){sd26_project(0);return;}','if(slot>=4u){if(slot<13u)sd26_project(0,slot);return;}')
edit('sd26_project.h','UI_SMALL static void sd26_project(int save)','UI_SMALL static void sd26_project(int save,uint32_t bank)')
edit('sd26_project.h','lcd_sync();sd25_mode=2;','lcd_sync();sd25_mode=(uint8_t)(bank-2u);')
edit('sd26_project.h','if(ok){sd26_session=1;sec_dirty=scene_extra_dirty=song_dirty=0;}','if(ok){song.g[G_SLOT]=(int16_t)(bank+1u);sd26_session=1;sec_dirty=scene_extra_dirty=song_dirty=0;}')
edit('sd26_project.h','"NO PROJECTS.K26"','"NO SD PROJECT FILE"')
# Reuse existing SAVE > TOOLS > NEW with its double-turn confirmation,
# but clear the full RAM project, not the previously saved files.
edit('ui_input.c','UI_SMALL static void project_new(void)','''#ifdef SDPROBE19_TARGET
UI_SMALL static void sd27_new(void);
#endif
UI_SMALL static void project_new(void)''')
edit('ui_input.c','''        project_new();
        ui_message("NEW LOOP, A-D KEPT");''','''#ifdef SDPROBE19_TARGET
        sd27_new();
#else
        project_new();
        ui_message("NEW LOOP, A-D KEPT");
#endif''')
p=src/'sd26_project.h'
p.write_text(p.read_text()+'\n#include "sd27_new.h"\n')
(src/'sd27_new.h').write_bytes(Path('tools/sd27_new.h').read_bytes())
