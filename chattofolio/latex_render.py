"""Safe LaTeX math subset for chattofolio. No TeX process, macros or file I/O."""
import io
import re
from functools import lru_cache
from PIL import Image, ImageOps
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth

TOKENS = re.compile(
    r"(?P<code>^(?:[ \t]*)(?P<fence>\x60{3,}|~{3,})[^\n]*\n.*?^(?:[ \t]*)(?P=fence)[ \t]*(?=\n|$)|(?P<ticks>\x60+)[^\n]*?(?P=ticks))"
    r"|(?<!\\)(?P<block>\\\[(?P<bracket>.*?)\\\]|\$\$(?P<double>.*?)\$\$)"
    r"|(?<!\\)(?P<inline>\\\((?P<paren>[^\n]*?)\\\)|\$(?![\s$])(?P<single>[^$\n]*?)(?<![\\\s])\$(?![\d$]))",
    re.S | re.M)

def tokens(s):
    start=0
    for m in TOKENS.finditer(s):
        if m.start()>start:
            yield 'text',s[start:m.start()],None
        if m['code']:
            yield 'text',m[0],None
        else:
            tex=next(m[k] for k in ('bracket','double','paren','single') if m[k] is not None)
            yield ('block' if m['block'] else 'inline'),m[0],tex
        start=m.end()
    if start<len(s):yield 'text',s[start:],None

@lru_cache(maxsize=128)
def render_math(tex, display=True):
    """Return a contrast-checked PNG and its point dimensions, or preserve source."""
    if len(tex)>2048 or tex.count('{')>100 or not tex.strip():return None
    import matplotlib as mpl
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import math_to_image
    t=tex.strip().replace('\n',' ')
    box=re.fullmatch(r'\\boxed\{(.+)\}',t)
    if box:t=box[1]
    t=re.sub(r'\\frac([0-9])([0-9])',r'\\frac{\1}{\2}',t)
    t=re.sub(r'\\mathbb\s+([A-Za-z])',r'\\mathbb{\1}',t)
    dpi=288
    buf=io.BytesIO()
    try:
        with mpl.rc_context({'text.usetex':False,'savefig.facecolor':'white','savefig.transparent':False}):
            math_to_image('$'+t+'$',buf,prop=FontProperties(size=15 if display else 12),
                          dpi=dpi,format='png',color='black')
        gray=Image.open(buf).convert('L')
        if gray.getextrema()[1]-gray.getextrema()[0]<100:return None
        im=ImageOps.colorize(gray,'#F5F5F5','#212121')
        if box:im=ImageOps.expand(ImageOps.expand(im,16,'#212121'),3,'#A6D2FF')
        scale=min(72/dpi,510/im.width,550/im.height)
        if scale<0.15:return None
        out=io.BytesIO()
        im.save(out,format='PNG')
        return out.getvalue(),im.width*scale,im.height*scale
    except (ValueError,RuntimeError,OverflowError,RecursionError,ZeroDivisionError):
        return None

def draw_text(canvas,part,font,y,new_page,validate):
    """Lay out text and math together. Unrecognized expressions remain literal."""
    row=[]
    width=0
    pending=True
    def flush(center=False):
        nonlocal row,width,y
        height=max([18]+[r[2]+6 for r in row])
        if y-height<44:
            canvas.showPage()
            new_page()
            y=699
        x=(612-width)/2 if center else 48
        for content,w,h in row:
            if isinstance(content,str):
                canvas.setFillColorRGB(245/255,245/255,245/255)
                canvas.setFont(font,12)
                canvas.drawString(x,y+9-height/2,content)
            else:
                canvas.drawImage(ImageReader(io.BytesIO(content)),x,y+13-(height+h)/2,w,h)
            x+=w
        row=[]
        width=0
        y-=height
    for kind,literal,tex in tokens(part.replace('\r\n','\n').replace('\r','\n').expandtabs(4)):
        img=render_math(tex,kind=='block') if tex is not None else None
        if img:
            if kind=='block':
                if row:flush()
                row=[img]
                width=img[1]
                flush(True)
                pending=False
            else:
                if width+img[1]>515:flush()
                row.append(img)
                width+=img[1]
                pending=True
            continue
        for word in re.findall(r'\n|[^\S\n]+|\S+',literal):
            if word=='\n':
                if pending:flush()
                pending=True
                continue
            validate(word)
            pending=True
            w=stringWidth(word,font,12)
            if width+w>515 and row:flush()
            if w<=515:
                row.append((word,w,0));width+=w
            else:
                for ch in word:
                    cw=stringWidth(ch,font,12)
                    if width+cw>515:flush()
                    row.append((ch,cw,0));width+=cw
    if pending:flush()
    return y
