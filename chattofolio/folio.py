"""python folio.py transcript.json output.pdf [unicode-font.ttf]"""
import json, sys, io, hashlib
from pathlib import Path
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader, PdfWriter

source, dest = map(Path, sys.argv[1:3])
raw = source.read_bytes()
data = json.loads(raw)
turns = data["messages"]
if not turns or len(turns)!=data["turns"] or data["complete"] is not True:
    raise ValueError("Incomplete transcript")
font = "Helvetica"
if len(sys.argv)>3:
    font = "Transcript"
    fm.registerFont(TTFont(font,sys.argv[3]))
buf = io.BytesIO()
c = Canvas(buf,pagesize=(612,792),invariant=1)
c.setTitle(data["title"])
files = {"transcript.json":raw}
def label(x,y,s,color,size=10,face="Helvetica-Bold"):
    c.setFillColor(HexColor(color))
    c.setFont(face,size)
    c.drawString(x,y,s)
def page():
    global y
    c.setFillColor(HexColor("#212121"))
    c.rect(0,0,612,792,fill=1,stroke=0)
    label(48,747,"P A L I M P S E S T    /    VAULT","#FFFFFF")
    label(535,747,"%03d"%c.getPageNumber(),"#D0D0D0")
    c.setStrokeColor(HexColor("#525252"))
    c.line(48,730,564,730)
    y=699
def space(n):
    if y-n<44:
        c.showPage()
        page()
def line(s):
    global y
    space(18)
    label(48,y,s,"#F5F5F5",12,font)
    y-=18
page()
count=0
for i,m in enumerate(turns,1):
    role=m["role"]
    color={"user":"#FFD299","assistant":"#A6D2FF"}[role]
    space(54)
    label(48,y,"%03d    /    %s"%(i,role.upper()),color)
    y-=24
    if not m["parts"]: raise ValueError("Missing content")
    for part in m["parts"]:
        if isinstance(part,str):
            for row in part.replace("\r\n","\n").replace("\r","\n").expandtabs(4).split("\n"):
                s=""
                for ch in row:
                    if not ch.isprintable() or (ord(ch)>126 if font=="Helvetica" else not fm.getFont(font).face.charToGlyph.get(ord(ch))):
                        raise ValueError("Use a compatible font or alternate renderer for "+repr(ch))
                    if fm.stringWidth(s+ch,font,12)>515:
                        k=s.rfind(" ")+1 or len(s)
                        line(s[:k])
                        s=s[k:]
                    s+=ch
                line(s)
        else:
            name=part["image"]
            if Path(name).name!=name or "/" in name or chr(92) in name: raise ValueError(name)
            path=source.parent/name
            if path.resolve().parent!=source.resolve().parent: raise ValueError(name)
            b=path.read_bytes()
            if hashlib.sha256(b).hexdigest()!=part["sha256"]: raise ValueError(name)
            im=Image.open(io.BytesIO(b))
            if getattr(im,"is_animated",False): raise ValueError("Render all frames separately")
            files["images/"+name]=b
            w,h=im.size
            scale=min(516/w,580/h,1)
            w,h=w*scale,h*scale
            space(h+18)
            c.drawImage(ImageReader(im),(612-w)/2,y-h,w,h,mask="auto")
            y-=h+18
            count+=1
    y-=18
if count!=data["visuals"]: raise ValueError("Visual count mismatch")
c.save()
writer=PdfWriter(clone_from=PdfReader(buf))
for name,b in files.items(): writer.add_attachment(name,b)
out=io.BytesIO()
writer.write(out)
check=PdfReader(out)
for name,b in files.items():
    if check.attachments[name][0]!=b: raise ValueError(name)
with dest.open("xb") as f: f.write(out.getvalue())
