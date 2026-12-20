"""Run with python test_latex.py alongside folio.py and latex_render.py."""
import json, subprocess, sys, tempfile, io
from pathlib import Path
from pypdf import PdfReader
from PIL import Image
from latex_render import tokens, render_math

sample=r"""Meaning \(C_R=D(W,K_R)\) and $H(C)$.
\[
\boxed{I(C;W)=H(C)-H(C\mid W)}
\]
$$\frac{P+Q}{2}$$
Costs $5 and $10.
""" + chr(96)+r"\(unrendered\)"+chr(96)+"\n"+chr(96)*3+"\n$x$\n"+chr(96)*3+"\n"+r"\[\unsupported{alpha}\]"
parts=list(tokens(sample))
assert ''.join(p[1] for p in parts)==sample
math=[render_math(t,k=='block') for k,l,t in parts if t]
assert len(math)==5 and math[-1] is None
for data,w,h in math[:-1]:
    lo,hi=Image.open(io.BytesIO(data)).convert('L').getextrema()
    assert hi-lo>100 and 0<w<=510 and 0<h<=550
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'transcript.json'
    dst=p.with_suffix('.pdf')
    p.write_text(json.dumps(dict(title='Rendering test',turns=1,visuals=0,complete=True,
        messages=[dict(role='user',parts=[sample])])))
    subprocess.run([sys.executable,str(Path(__file__).with_name('folio.py')),str(p),str(dst)],check=True)
    pdf=PdfReader(dst)
    assert pdf.attachments['transcript.json'][0]==p.read_bytes()
    assert len(pdf.pages[0].images)==4
    txt=pdf.pages[0].extract_text()
    assert 'unrendered' in txt and 'unsupported' in txt and '$10' in txt and '$x$' in txt
print('Math rendering and preservation passed')
