"""python edition.py clean/transcript.json selection.json output.pdf"""
import base64, html, io, json, re, sys
from pathlib import Path
from urllib.parse import urlsplit
from markdown_it import MarkdownIt
from PIL import Image
from weasyprint import HTML
from pypdf import PdfReader, PdfWriter
from privacy import digest, marker
from latex_render import tokens, render_math

esc = html.escape
md = MarkdownIt("commonmark", {"html": False}).enable(["table","strikethrough"])
def require_asset(*args):
    raise ValueError("Supply inline images as reviewed visual parts")
md.renderer.rules["image"] = require_asset
md.validateLink = lambda s: urlsplit(s).scheme.lower() in ("http","https","mailto")
command = re.compile(r"(?:(?:please|plz)\s+)?(?:cast chattofolio|export (?:this|as pdf|to pdf)|retry (?:the )?(?:upload|download)|send (?:the )?download link)[.! ]*",re.I)

def select(raw, plan):
    data = json.loads(raw)
    msgs = data["messages"]
    if (not msgs or data["complete"] is not True or data["turns"] != len(msgs)
        or plan["source_sha256"] != digest(raw)
        or sum(isinstance(p,dict) for m in msgs for p in m["parts"]) != data["visuals"]):
        raise ValueError("Stale selection or incomplete source")
    abstract = plan["abstract"].strip()
    if not abstract or marker.search(abstract):
        raise ValueError("Review the request abstract")
    omit = set(plan.get("utility_only", []))
    if any(type(i)!=int or not 0<=i<len(msgs) for i in omit):
        raise ValueError("Invalid utility index")
    kept = []
    for i,m in enumerate(msgs):
        parts = m["parts"]
        if i in omit:
            if not all(isinstance(p,str) for p in parts):
                raise ValueError("Review visual separately")
            continue
        if (i not in plan.get("keep",[]) and m["role"]=="user" and len(parts)==1
            and isinstance(parts[0],str) and command.fullmatch(parts[0].strip())):
            continue
        kept.append(m)
    if not kept:
        raise ValueError("No substantive turns found")
    data.update(messages=kept, turns=len(kept), abstract=abstract)
    return data

def uri(b,fmt):
    return 'data:image/'+fmt+';base64,'+base64.b64encode(b).decode()

def format_text(s):
    slots = {}
    pieces = []
    for kind, literal, tex in tokens(s):
        if tex is None:
            pieces.append(literal)
            continue
        key = 'FOLIOMATH'+digest(s.encode())+str(len(slots))+'END'
        obj = render_math(tex,kind=="block")
        if obj:
            b,w,h = obj
            slots[key] = f'<img class="{kind}" style="width:{w}pt" src="{uri(b,"png")}">'
        else:
            print("Formula preserved literally",file=sys.stderr)
            slots[key] = esc(literal)
        pieces.append(key)
    result = md.render(''.join(pieces))
    for key,value in slots.items():
        if result.count(key)!=1 or re.search(r'<[^>]*'+key,result):
            raise ValueError("Review formula placement")
        result = result.replace(key,value)
    return result

CSS = """
@page {background:#212121;size:letter;margin:52pt 49pt 48pt;
 @top-left {content:'PALIMPSEST    /    VAULT';color:#bdbdbd;font:9pt monospace;letter-spacing:1pt}
 @bottom-right {content:counter(page) '   /   ' counter(pages);color:#bdbdbd;font:9pt monospace}}
html {background:#212121;color:#f5f5f5;print-color-adjust:exact}
body {margin:0;font:11pt/1.5 'Courier New','Liberation Mono',monospace;overflow-wrap:anywhere}
header {break-inside:avoid;margin-bottom:22pt}
h1,h2,h3,h4,h5,h6,.label {break-after:avoid;color:white;line-height:1.25;margin:13pt 0 7pt}
h1 {font-size:17pt} h2 {font-size:14pt} h3 {font-size:12pt}
header h1 {font-size:22pt;margin:0 0 16pt}
.label {font-weight:bold;font-size:9pt;letter-spacing:1.2pt;border-top:1px solid #525252;padding-top:12pt}
header .label {border:0;padding:0}
.user,header .label {color:#ffd299}
.assistant,a {color:#a6d2ff}
p,ol,ul,pre,table,blockquote {margin:6pt 0 10pt;orphans:2;widows:2}
ul,ol {padding-left:20pt}
pre,code {font:10pt/1.45 monospace;background:#191919;white-space:pre-wrap;overflow-wrap:anywhere}
pre {padding:10pt;box-decoration-break:clone}
blockquote {padding-left:12pt;border-left:2pt solid #777}
table {border-collapse:collapse;width:100%;font-size:10pt;table-layout:fixed}
th,td {text-align:left;vertical-align:top;border-bottom:1px solid #525252;padding:5pt}
th {background:#313131} tr {break-inside:avoid}
img {max-width:100%;max-height:600pt;object-fit:contain}
.block,.visual {display:block;margin:12pt auto;break-inside:avoid}
.inline {vertical-align:middle}
"""
def build(source,plan,dest):
    data = select(source.read_bytes(),json.loads(plan.read_bytes()))
    files = {"transcript.json":json.dumps(data,ensure_ascii=False,indent=2).encode()}
    body = ['<header><h1>'+esc(data["title"])+'</h1><div class="label">ABSTRACT</div>'+
            esc(data["abstract"])+'</header>']
    for i,m in enumerate(data["messages"],1):
        role = m["role"]
        label = {"user":"PROMPT","assistant":"RESPONSE"}[role]
        body.append(f'<div class="label {role}">{i:02} &nbsp; {label}</div>')
        for part in m["parts"]:
            if isinstance(part,str):
                body.append(format_text(part))
                continue
            name = part["image"]
            path = source.parent/name
            if path.name!=name or path.resolve().parent!=source.resolve().parent:
                raise ValueError("Invalid asset path")
            b = path.read_bytes()
            im = Image.open(io.BytesIO(b))
            if im.format not in ("PNG","JPEG") or getattr(im,'is_animated',False) or digest(b)!=part["sha256"]:
                raise ValueError("Review original media")
            files["images/"+name]=b
            body.append(f'<img class="visual" src="{uri(b,im.format.lower())}">')
    pdf = HTML(string='<!doctype html><meta charset=utf-8><style>'+CSS+'</style>'+''.join(body)).write_pdf()
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    writer.add_metadata({"/Title":data["title"]})
    for name,b in files.items():
        writer.add_attachment(name,b)
    buf = io.BytesIO()
    writer.write(buf)
    result = PdfReader(buf)
    if any(result.attachments[k]!=[v] for k,v in files.items()):
        raise ValueError("Attachment mismatch")
    with dest.open("xb") as f:
        f.write(buf.getvalue())

if __name__=="__main__":
    build(*map(Path,sys.argv[1:4]))
