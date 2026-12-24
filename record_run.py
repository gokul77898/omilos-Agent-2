"""Record actual CLI stdout with timestamps; render a silent terminal-session video.
Video is an explicitly time-condensed playback of genuine process output, not a fabricated UI."""
from __future__ import annotations
import argparse,getpass,json,os,subprocess,sys,time,textwrap,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

def record(cmd,log,env):
    t0=time.monotonic();events=[{"t":0,"text":"$ "+' '.join(cmd)}]
    print(events[0]["text"],flush=True)
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env,text=True,bufsize=1) as p:
        for line in p.stdout:
            line=line.rstrip()
            secret=env.get("META_ACCESS_TOKEN","")
            if secret:line=line.replace(secret,"[REDACTED]")
            print(line,flush=True);events.append({"t":time.monotonic()-t0,"text":line})
        rc=p.wait()
    events.append({"t":time.monotonic()-t0,"text":f"Process exited: {rc}"})
    log.write_text(json.dumps({"runtime_seconds":events[-1]["t"],"exit_code":rc,"events":events},ensure_ascii=False,indent=2))
    return events,rc

def render(events,out):
    fontpath="/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
    font=ImageFont.truetype(fontpath,23)
    small=ImageFont.truetype(fontpath,17);bold=ImageFont.truetype(fontpath,27)
    w,h=1440,900; lines=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);playlist=[];total=len(events)
        for i,event in enumerate(events):
            timestamp=f"[{event['t']:7.1f}s] "
            wrapped=textwrap.wrap(timestamp+event["text"],width=92,replace_whitespace=False) or [""]
            lines.extend(wrapped)
            im=Image.new("RGB",(w,h),"#0B1524");d=ImageDraw.Draw(im)
            d.rounded_rectangle((32,32,w-32,h-32),radius=24,fill="#111F32",outline="#29445A",width=2)
            d.text((68,61),"LEGALS N A P S  /  TOPIC AGENT",font=bold,fill="#A7E6CC")
            d.text((68,105),"RECORDED REAL TERMINAL SESSION  •  TIME-CONDENSED  •  NO MOCK DATA",font=small,fill="#A8B5C5")
            d.line((65,145,w-65,145),fill="#29445A",width=2)
            y=168
            for line in lines[-23:]:
                color="#8EE4B4" if any(t in line for t in ["VERIFIED","MATCH","EXCEL SAVED","ACTUAL FINAL"]) else "#D7E3EE"
                d.text((68,y),line,font=font,fill=color);y+=29
            d.text((68,h-69),f"Recorded event {i+1}/{total}   •   elapsed {event['t']:.1f} seconds   •   tokens redacted",font=small,fill="#A8B5C5")
            img=root/f"frame{i:04d}.png";im.save(img)
            real_gap=(events[i+1]["t"]-event["t"]) if i+1<total else 5
            duration=max(1.25,min(3,real_gap)) if i+1<total else 6
            playlist.append(f"file '{img}'\nduration {duration:.3f}\n")
        playlist.append(f"file '{img}'\n");manifest=root/"frames.txt";manifest.write_text("".join(playlist))
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(manifest),"-vf","fps=25,format=yuv420p","-c:v","libx264","-movflags","+faststart",str(out)],check=True)
    print("SESSION VIDEO SAVED",out,flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--date",required=True);ap.add_argument("--out",required=True);ap.add_argument("--recording",required=True)
    a=ap.parse_args();root=Path(a.recording);root.parent.mkdir(parents=True,exist_ok=True)
    token=getpass.getpass("Meta access token (hidden; not recorded): ")
    env=os.environ.copy();env["META_ACCESS_TOKEN"]=token
    cmd=[sys.executable,"-u","official_match.py","--date",a.date,"--out",a.out]
    events,rc=record(cmd,root.with_suffix(".json"),env)
    render(events,root.with_suffix(".mp4"));raise SystemExit(rc)
if __name__=="__main__":main()
