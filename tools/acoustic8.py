#!/usr/bin/env python3
"""Kitten FM-1 V03: replace redundant factory SAMPLE sets with a compact recorded acoustic bank.
Run after kitten_acoustic_v02.py, after generating the V02 sample header. No project/USR layout changes.
All upstream recordings pinned to a Git commit AND checked against their Git blob SHA-1.
"""
from pathlib import Path
import hashlib, json, math, os, re, sys, time, urllib.parse, urllib.request
import numpy as np
from scipy import signal
import soundfile as sf

MANIFEST = Path(__file__).with_name("acoustic8.json")
SETS = json.loads(MANIFEST.read_text())
ORDER = [s["name"] for s in SETS] + ["PERC"]
EXPECTED_ROOTS = {s["name"]: [g[0]["target"]+s["rootShift"] for g in s["groups"]] for s in SETS}
ORIG_ORDER = ["PIANO","BASS","VIBES","HORNS","STRGS","FLUTE","SCRCH","PERC"]

def header_numbers(path):
    txt=Path(path).read_text()
    n=int(re.search(r"SMP_DATA\[(\d+)\]",txt).group(1))
    ztxt=re.search(r"SMP_ZONES\[\] = \{(.*?)\n\};",txt,re.S).group(1)
    zones=[tuple(map(int,re.findall(r"-?\d+",line))) for line in re.findall(r"\{([^{}]+)\}",ztxt)]
    stxt=re.search(r"SMP_SETS\[\] = \{(.*?)\n\};",txt,re.S).group(1)
    sets=[(name,int(z),int(nz)) for name,z,nz in re.findall(r'\{"([^"]+)",\s*(\d+),\s*(\d+)\}',stxt)]
    return n,zones,sets

def source_blob(src,cache):
    sha=src["sha"]
    p=cache/(sha+Path(src["path"]).suffix)
    def good(data): return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==sha
    if p.exists() and good(p.read_bytes()):
        return p
    cache.mkdir(parents=True,exist_ok=True)
    url="https://raw.githubusercontent.com/"+src["repo"]+"/"+src["ref"]+"/"+urllib.parse.quote(src["path"],safe="/")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Kitten-FM1-sample-builder"}),timeout=45) as r:
                data=r.read(15_000_001)
            if len(data)>15_000_000 or not good(data):
                raise ValueError(f"source hash/size mismatch: {src['path']}")
            p.write_bytes(data);return p
        except Exception:
            if attempt==2:raise
            time.sleep(2**attempt)
    raise RuntimeError("unreachable")

def detect_near(x,sr,note):
    """YIN-like estimate near the verified filename's nominal pitch, to trim small tuning offsets.
    The limited search intentionally cannot invent octave transpositions from strong overtones."""
    start=min(len(x)//3,int(.14*sr)); w=x[start:start+int(.25*sr)]
    if len(w)<int(.10*sr): return float(note),0.
    w=w-np.mean(w)
    exp=sr/(440*2**((note-69)/12))
    left=max(2,int(exp*2**(-1.3/12)));right=min(len(w)//2-2,int(exp*2**(1.3/12))+2)
    if left>=right:return float(note),0.
    nn=len(w)-right-1
    a=w[:nn]
    scores=np.array([np.dot(a,w[i:i+nn])/(np.linalg.norm(a)*np.linalg.norm(w[i:i+nn])+1e-12) for i in range(left,right+1)])
    k=int(np.argmax(scores));lag=float(k+left)
    if 0<k<len(scores)-1:
        den=scores[k-1]-2*scores[k]+scores[k+1]
        if abs(den)>1e-9: lag+=float(np.clip(.5*(scores[k-1]-scores[k+1])/den,-.5,.5))
    measured=69+12*math.log2(sr/lag/440)
    return (measured if abs(measured-note)<.8 and scores[k]>.45 else float(note)),float(scores[k])

def recording(src,rate,frames,cache):
    fn=source_blob(src,cache)
    a,sr=sf.read(fn,dtype="float64",always_2d=True)
    if not len(a) or not np.isfinite(a).all():raise ValueError(src["path"])
    x=a.mean(axis=1)
    # A stereo mic pair occasionally cancels in mono; choose the stronger microphone if severe.
    crms=np.sqrt(np.mean(a*a,axis=0));mrms=np.sqrt(np.mean(x*x))
    if mrms < .5*max(crms):x=a[:,int(np.argmax(crms))]
    x=signal.sosfilt(signal.butter(2,18,"highpass",fs=sr,output="sos"),x)
    pk=float(np.max(np.abs(x)))
    if pk<1e-5:raise ValueError(f"silent sample {src['path']}")
    onset=int(np.argmax(np.abs(x)>.018*pk))
    x=x[max(0,onset-int(.002*sr)):]
    if 'Kawai/' in src["path"]:
        w=x[int(.07*sr):int(.62*sr)]
        nfft=sr*2
        spec=np.abs(np.fft.rfft(w*np.hanning(len(w)),nfft))
        freq=440*2**((src["nominal"]-69)/12)
        peaks=[np.max(spec[round(f*1.94):round(f*2.06)+1]) for f in [freq/2,freq,freq*2]]
        print('KAWAI CHECK',src['nominal'],'peak Hz',np.argmax(spec)/2,'octaves',np.round(np.array(peaks)/spec.max(),3),flush=True)
    note,confidence=detect_near(x,sr,src["nominal"])
    ratio=2**((src["target"]-note)/12)
    # Bandlimited downsampling first, then small interval transposition by resampling.
    from fractions import Fraction
    factor=Fraction(rate/(sr*ratio)).limit_denominator(4096)
    y=signal.resample_poly(x,factor.numerator,factor.denominator)
    if len(y)<frames:raise ValueError(f"recording too short {src['path']}: {len(y)/rate:.2f}s")
    y=y[:frames].copy()
    y[:max(1,int(rate*.002))]*=np.linspace(0,1,max(1,int(rate*.002)))
    print(f"  {Path(src['path']).name:38s} source {src['nominal']:2d} pitch {note:.2f} corr {confidence:.2f} -> {src['target']:2d}",flush=True)
    return y

def make_group(group,rate,n,cache,loader=recording):
    y=np.zeros(n)
    for src in group:
        x=loader(src,rate,n,cache)
        pk=np.max(np.abs(x))
        if pk<1e-8:raise ValueError("silent recorded layer")
        # Level-match the recordings before layering. Limit rather than clipping.
        y+=(x/pk)*src["weight"]
    peak=np.max(np.abs(y))
    if peak<1e-7:raise ValueError("silent/mutually cancelled layer blend")
    return .94*y/peak

def planned_lengths(budget):
    # Piano gets more key zones (7 instead of 4), basses use 16 kHz, sustained strings retain the attack.
    mins={"piano":.64,"sus":.62,"oneshot":.62}
    maxs={"piano":.91,"sus":.92,"oneshot":.98}
    def at(f):
        return {s["name"]:int(s["rate"]*(mins[s["kind"]]+f*(maxs[s["kind"]]-mins[s["kind"]]))) for s in SETS}
    def cost(frames):
        return sum(len(s["groups"])*((frames[s["name"]]+3)//2+2) for s in SETS)
    if cost(at(0))>budget:raise RuntimeError(f"V02 instrument memory insufficient: {budget} < {cost(at(0))}; not building an oversized image")
    lo,hi=0.,1.
    for _ in range(35):
        mid=(lo+hi)/2
        if cost(at(mid))<=budget:lo=mid
        else:hi=mid
    plan=at(lo)
    assert cost(plan)<=budget
    return plan,cost(plan)

PRESETS = {
 "PIANO":("KAWAI GRAND",[0,0,0,1,127,0,0,0],(0,112,0,62),0,(0,0,0,18),()),
 # BASS retains the old no-primary-preset rule; the last extra is CONTRABASS.
 "VIOLIN":("SOLO VIOLIN",[0,0,0,1,127,0,0,0],(4,110,122,59),0,(0,0,0,16),()),
 "VIOLA":("VIOLA",[0,0,0,1,127,0,0,0],(4,110,122,65),0,(0,0,0,16),()),
 "STRGS":("ORCH STRGS",[0,0,0,1,127,0,0,0],(8,110,122,72),0,(0,0,0,22),()),
 "CELLO":("CELLO",[0,0,0,1,127,0,0,0],(4,110,122,65),0,(0,0,0,16),()),
 "EBASS":("ELECT BASS",[0,0,0,0,127,0,0,0],(0,127,127,36),1,(0,0,0,0),()),
 "PERC":("ACOUSTIC KIT",[0,0,0,0,127,0,0,0],(0,127,127,60),0,(0,0,0,6),()),
}
EXTRAS=[
 ("STRGS","SLOW STR",[0,0,0,1,106,0,0,0],(49,104,110,88),0,(0,20,0,36),()),
 ("CELLO","CELLO SHORT",[0,0,0,0,121,0,0,0],(2,61,0,28),0,(0,0,0,10),()),
 ("BASS","CONTRABASS",[0,0,0,0,127,0,0,0],(0,127,127,38),1,(0,0,0,4),()),
]

# Installed in SLOOP's generator. Each zone has its own native sample rate. All loop states still use its
# original IMA ADPCM encoder and zone structs. Long strings/piano have a pitch-matched crossfade.
ENTRIES=r'''
def cc0_entries(setname, kind):
    files=sorted((CC0 / setname).glob("*.wav"))
    rate=SET_RATE[setname]
    out=[]
    for p in files:
        sr,x=wav(p)
        if sr!=rate: raise ValueError(f"{p}: rate {sr} != {rate}")
        m=re.search(r"_m(\d+)\.wav$",p.name)
        if not m: raise ValueError(f"{p}: missing explicit MIDI root")
        root=int(m.group(1))
        x=list(x);n=len(x)
        if n<int(.5*rate): raise ValueError(f"{p}: sample too short")
        loop=None
        if kind in ("piano","sus"):
            if kind=="piano":
                # Preserve the attack, compensate the natural decay only after 300 ms to create
                # a steady quiet tail which the instrument envelope can fade out.
                a0=int(.30*rate);w=max(1,int(.02*rate))
                rms=[max(1e-6,(sum(v*v for v in x[max(0,i-w):i+w])/(2*w))**.5) for i in range(0,n,w)]
                ref=rms[a0//w]
                gains=[min(2.5,ref/r) for r in rms]+[min(2.5,ref/rms[-1])]
                for i in range(a0,n):
                    k=i//w;t=i%w/w
                    x[i]*=gains[k]*(1-t)+gains[k+1]*t
            le=n-1;xf=int(.055*rate)
            lo=max(xf+2,int(.30*rate));hi=min(int(.57*rate),le-2*xf)
            if hi<=lo: raise ValueError(f"{p}: no usable sustain loop")
            ls=best_loop_start(x,le,xf,lo,hi)
            for i in range(xf):
                a=i/xf
                x[le-xf+i]=x[le-xf+i]*(1-a)+x[ls-xf+i]*a
            loop=(ls,le)
        else:
            fade=min(n//5,int(.095*rate))
            for i in range(fade):x[n-fade+i]*=1-i/fade
        pk=peak(x)
        if pk<1e-7:raise ValueError(f"{p}: silent")
        out.append((p.name,[int(v*29000/pk) for v in x],loop,root))
    if not out:raise ValueError(f"missing recorded set {setname}")
    return out

'''

def patch_generator(root):
    p=root/"tools/gen_samples.py";s=p.read_text()
    if 'NO_SET_PRESET = {"BASS"}' not in s:raise RuntimeError("not expected Kitten V02 sample preset layout")
    a=s.index("CC0_SETS = [");b=s.index("MEASURED_TUNING",a)
    s=s[:a]+"CC0_SETS = "+repr([(s["name"],s["kind"]) for s in SETS]+[("KIT","kit")])+"\nSET_RATE = "+repr({v["name"]:v["rate"] for v in SETS})+"\n"+s[b:]
    a=s.index("SET_PRESETS = {");b=s.index("# sets that get no preset",a)
    s=s[:a]+"SET_PRESETS = "+repr(PRESETS)+"\n"+s[b:]
    a=s.index("EXTRA_PRESETS = [");b=s.index("KIT_BASE",a)
    s=s[:a]+"EXTRA_PRESETS = "+repr(EXTRAS)+"\n\n"+s[b:]
    a=s.index("def cc0_entries(");b=s.index("def best_loop_start",a);s=s[:a]+ENTRIES.lstrip('\n')+s[b:]
    a=s.index("    def cc0_set(");b=s.index("    def header(",a);chunk=s[a:b]
    if chunk.count("sr=TR,")!=1:raise RuntimeError("sample zone rate placement changed")
    s=s[:a]+chunk.replace("sr=TR,","sr=SET_RATE[name],")+s[b:]
    # Small (2 dB) balance improvement on quieter cymbals and shaker, same Acoustic recordings.
    for role,old,new in [("chh",-9,-7),("ohh",-9,-7),("ride",-9,-7),("shaker",-8,-6)]:
        x=f'"{role}": {old}'
        if s.count(x)!=1:raise RuntimeError("Acoustic gain table changed: "+role)
        s=s.replace(x,f'"{role}": {new}')
    p.write_text(s)

def patch_editor(root):
    p=root/"web/editor.html";s=p.read_text()
    old='"PIANO", "BASS", "VIBES", "HORNS", "STRGS", "FLUTE", "SCRCH", "PERC", "USR1", "USR2", "USR3", "USR4"'
    new=', '.join(json.dumps(n) for n in ORDER+["USR1","USR2","USR3","USR4"])
    if old not in s:raise RuntimeError("V02 editor sample names changed")
    s=s.replace(old,new)
    # Mock presets follow the same stable list order as the hardware; actual connected editor reads the firmware.
    a=s.index('    { name: "SAMPLE", titles:');b=s.index('    { name: "VOICE", titles:',a);chunk=s[a:b]
    k=chunk.index('      presets: [')
    rows=[]
    for i,name in enumerate(ORDER):
        if name=="BASS":continue
        pn,e,env,mono,_,_=PRESETS[name];e=list(e);e[0]=i
        rows.append(f'P({json.dumps(pn)}, {json.dumps(e)}, {json.dumps(list(env))}, {mono})')
    for name,pn,e,env,mono,_,_ in EXTRAS:
        e=list(e);e[0]=ORDER.index(name)
        rows.append(f'P({json.dumps(pn)}, {json.dumps(e)}, {json.dumps(list(env))}, {mono})')
    s=s[:a]+chunk[:k]+'      presets: ['+',\n        '.join(rows)+'] },\n'+s[b:]
    p.write_text(s)

def prepare(root,baseline,loader=recording):
    n,z,sets=header_numbers(baseline)
    if [v[0] for v in sets]!=ORIG_ORDER:raise ValueError(f"unexpected original bank: {sets}")
    kit_off=z[sets[-1][1]][0]
    # Reserve 4 KiB for the added zone records, labels, version and linker layout.
    plan={'PIANO':16900,'BASS':12333,'VIOLIN':16443,'VIOLA':14914,'STRGS':14914,'CELLO':13423,'EBASS':12333}
    encoded=sum(len(v["groups"])*((plan[v["name"]]+3)//2+2) for v in SETS)
    assert encoded<203000
    print("V02 sample bytes",n,"instrument bytes",kit_off,"V03 planned bytes",encoded,flush=True)
    assets=root/"assets/samples-cc0";cache=root/"build/v03-recordings";audit=[]
    for s in SETS:
        name=s["name"];rate=s["rate"];d=assets/name;d.mkdir(parents=True,exist_ok=True)
        for f in d.glob("*.wav"):f.unlink()
        for i,group in enumerate(s["groups"]):
            frames=plan[name];rootnote=group[0]["target"]+s["rootShift"]
            y=make_group(group,rate,frames,cache,loader)
            out=d/f"{i:02d}_m{rootnote}.wav";sf.write(out,y,rate,subtype="PCM_16")
            audit.append({"set":name,"root":rootnote,"rate":rate,"frames":frames,"sources":group})
    # Removed sets are deliberately not referenced by the generator. Delete temporary cloned assets
    # to prevent preview tools picking them up. Keep all factory Acoustic drum WAVs untouched.
    for old in ("VIBES","HORNS","FLUTE","SCRCH"):
        for f in (assets/old).glob("*.wav"):f.unlink()
    patch_generator(root);patch_editor(root)
    p=root/"firmware/src/splash.c";s=p.read_text()
    if '"V02"' not in s:raise RuntimeError("expected V02 splash")
    p.write_text(s.replace('"V02"','"V03 ORQUESTA"').replace('"15-12-2026"','"19-12-2026"').replace('"PREVIEW / EDITOR"','"SAMPLES / PREVIEW"'))
    (root/"build/v03-sample-audit.json").write_text(json.dumps({"v02_adpcm_bytes":n,"v02_instrument_bytes":kit_off,"v03_max_instrument_bytes":encoded,"zones":audit},indent=2))
    (assets/"V03_CREDITS.txt").write_text("V08 recorded sample bank — CC0 1.0\nGrand piano: Versilian Community Sample Library, Kawai (Player, v3).\nViolin, Viola Section, Cello Section, Violin Section, Contrabass: VSCO-2 CE, Sam Gossner / Simon Dalzell.\nElectric bass: FreePats Finger Bass YR, Andrea Biasior (2019), Yamaha RBX.\nAll source paths, commits and blob SHAs: v03-sample-audit.json. Acoustic: original V02 CC0 sources.\n")

def verify(root,baseline,header):
    base_n,base_z,base_sets=header_numbers(baseline)
    n,z,sets=header_numbers(header)
    assert [s[0] for s in sets]==ORDER,sets
    assert n<=base_n+6300,(n,base_n)
    for v,(name,i,nz) in zip(SETS,sets[:-1]):
        zs=z[i:i+nz];assert [a[5]//16 for a in zs]==EXPECTED_ROOTS[name],(name,zs)
        assert len(zs)==len(v["groups"])
        for a in zs:
            off,frames,ls,le,rate,r,pred,idx,lo,hi,loop=a
            assert off+(frames+1)//2<=n and lo<=r//16<=hi and 0<=idx<=88
            assert rate==round(v["rate"]/44100*65536)
            assert bool(loop)==(v["kind"] in ("piano","sus"))
            if loop:assert 0<=ls<le<frames
        assert zs[0][8]==0 and zs[-1][9]==127
        assert all(a[9]+1==b[8] for a,b in zip(zs,zs[1:]))
    # Acoustic GM mapping, lengths and rates must remain identical (only modest level changes).
    a=base_z[base_sets[-1][1]:base_sets[-1][1]+base_sets[-1][2]]
    b=z[sets[-1][1]:sets[-1][1]+sets[-1][2]]
    assert len(a)==len(b) and [x[1:6]+x[8:] for x in a]==[x[1:6]+x[8:] for x in b]
    print(f"V08 sample bank PASS: {len(sets)} sets, {len(z)} zones, ADPCM {n} bytes vs V02 {base_n}; delta {n-base_n} bytes; Acoustic layout, USR set indices preserved",flush=True)

if __name__=="__main__":
    if len(sys.argv)<4:raise SystemExit("usage: script prepare|verify SLOOP_ROOT V02_HEADER [V03_HEADER]")
    mode=sys.argv[1];root=Path(sys.argv[2]);base=Path(sys.argv[3])
    if mode=="prepare":prepare(root,base)
    elif mode=="verify":verify(root,base,Path(sys.argv[4]))
    else:raise SystemExit(mode)
