import json, tempfile, sys
from pathlib import Path
from edition import build, select, digest, PdfReader, Image

def test(d):
    im = d/'chart.png'
    Image.new('RGB',(180,60),'#4183ac').save(im)
    msgs = [
        ("user",["Why did the counts change?"]),
        ("assistant",["## Two different windows\n\nThe **first** count covers one day. The second covers two.\n\n| Window | Count |\n|---|---:|\n| One day | 8 |\n| Two days | 16 |\n\nBoth average $16/2=8$ per day."]),
        ("user",["retry the upload"]),
        ("assistant",["Upload done."]),
        ("user",["Export this and explain why the totals differ."]),
        ("assistant",["Same rate, longer window.\n\n```python\nprint('cast chattofolio')\n```",{"image":im.name,"sha256":digest(im.read_bytes())},"[Details](https://example.org/)\n\n"+"More observations. "*220+"Last line."]),
        ("user",["cast chattofolio"])]
    raw=json.dumps(dict(title="Counting across time",complete=True,turns=len(msgs),visuals=1,
        messages=[dict(role=r,parts=p) for r,p in msgs])).encode()
    plan=dict(abstract="The prompter asked why two totals differed and whether the daily rate had changed.",source_sha256=digest(raw),utility_only=[3])
    src,p,out=d/'clean.json',d/'selection.json',d/'book.pdf'
    src.write_bytes(raw)
    p.write_text(json.dumps(plan))
    build(src,p,out)
    pdf=PdfReader(out)
    text=' '.join(' '.join(page.extract_text() for page in pdf.pages).split())
    assert 'ABSTRACT' in text and 'Upload done.' not in text and 'Last line.' in text
    assert 'retry the upload' not in text and 'cast chattofolio' in text and 'Export this and' in text
    assert json.loads(pdf.attachments['transcript.json'][0])['messages']==[json.loads(raw)['messages'][i] for i in (0,1,4,5)]
    assert pdf.attachments['images/chart.png']==[im.read_bytes()]
    for bad in [dict(source_sha256='x'),dict(utility_only=[5]),dict(abstract='@example')]:
        try:select(raw,{**plan,**bad})
        except ValueError:continue
        raise AssertionError(bad)
    print("Edition checks passed")
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        test(Path(sys.argv[1] if len(sys.argv)>1 else d))
