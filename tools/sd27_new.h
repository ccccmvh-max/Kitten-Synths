/* NEW starts a clean RAM project without writing any internal or SD storage. */
UI_SMALL static void sd27_new(void)
{
    if(song.playing||transport_req||rec_wait||!audio_quiet()){ui_message("STOP / RELEASE");return;}
    sd26_session=1;
    fm1_irq_off();
    for(unsigned i=0;i<4;i++){proj_slot[i].magic=0;scene_extra_valid[i]=0;}
    arr_defaults(&arrangement);arrangement_enabled=0;live_sec=-1;
    sec_dirty=scene_extra_dirty=song_dirty=0;
    fm1_irq_on();
    project_new();                 /* existing six-track stock sounds, mix, drum trims and empty steps */
    edits_used=0;                  /* discard volatile, edited-preset overrides for the previous project */
    memset(az_on,0,sizeof az_on);
    memset(sd24_sel,0,sizeof sd24_sel);
    fav_at=-1;undo.valid=0;song.sel=ui.cursor=ui.bank=ui.note_k=0;
    if(song.g[G_SLOT]<5)song.g[G_SLOT]=5;
    ui_message("NEW SD PROJECT");
}
