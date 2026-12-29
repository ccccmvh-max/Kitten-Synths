from pathlib import Path
src=Path('sloop/firmware/src')
def edit(file,a,b):
 p=src/file
 s=p.read_text()
 assert a in s,a
 p.write_text(s.replace(a,b))
edit('splash.c','V08 ACOUSTIC','V09 AUTODRUM')
edit('felucca.c','#include "ui_studio.c"','#define KITTEN_AUTO_DEVICE 1\n#include "ui_studio.c"')
u='ui_studio.c'
for f in [u,'ui_input.c']:
 edit(f,'(drum_page + 1u) % 3u','(drum_page + 1u) % 4u')
edit(u,'drum_page + s, 0, 2','drum_page + s, 0, 3')
a='UI_SMALL static void drum_screen_draw(void)\n{'
edit(u,a,Path('tools/auto9.h').read_text()+'\n'+a+'''
    if(drum_page==3){
        if(ui.force)ad_draw();
        return;
    }
    ad_arm=0;
''')
edit(u,'        b = k;\n        if ((b == B_OCTDN','''        b = k;
        if(drum_page==3 && (b==B_OCTDN || b==B_OCTUP)){
            ad_go(b==B_OCTDN);return;
        }
        ad_arm=0;
        if ((b == B_OCTDN''')
edit(u,'    if (drum_page == 2u && notes)', '''    if(drum_page==3){
        for(k=0;k<4;k++)if((s=panel_enc(EN_K1+k))){
            ad_k[k]=(uint8_t)clamp(ad_k[k]+s,0,k?100:15);
            ad_arm=0;ui.force=1;
        }
        return;
    }
    if (drum_page == 2u && notes)''')
