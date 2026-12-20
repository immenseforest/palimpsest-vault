from privacy import prepare,digest
import json,sys,subprocess,io,tempfile
from pathlib import Path
from PIL import Image, PngImagePlugin
from pypdf import PdfReader

with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    png=d/"TestAlias.png"
    meta=PngImagePlugin.PngInfo()
    meta.add_text("author","TestAlias")
    Image.new("RGB",(100,80),"white").save(png,pnginfo=meta)
    a="TestAlias and @fixture_9 https://x.com/fixture_9/status/789"
    b="Thomas Aquinas  \nBegriff (x+y)\tcontact@example.org"
    asset={"image":png.name,"sha256":digest(png.read_bytes())}
    raw={"title":"TestAlias","complete":True,"turns":2,"visuals":1,
         "messages":[{"role":"user","parts":[a,asset]},{"role":"assistant","parts":[b]}]}
    src=d/"src.json"
    src.write_text(json.dumps(raw))
    r={"reviewed":True,"source_sha256":digest(src.read_bytes()),"text":{"title":[[0,9,"Participant A"]],
       "0.0":[[0,9,"Participant A"],[14,24,"Participant A"],[25,len(a),"Social link"]]},"images":{"0.1":[[2,3,10,12]]}}
    rev=d/"r.json"
    out=d/"clean"
    for bad in [dict(r,reviewed=False),dict(r,source_sha256="stale"),dict(r,text={}),dict(r,images={})]:
        rev.write_text(json.dumps(bad))
        try: prepare(src,rev,out)
        except (ValueError,KeyError): pass
        else: raise AssertionError("Unsafe input accepted")
        assert not out.exists()
    rev.write_text(json.dumps(r))
    prepare(src,rev,out)
    pdf=d/"check.pdf"
    subprocess.run([sys.executable,str(Path(__file__).with_name("folio.py")),str(out/"transcript.json"),str(pdf)],check=True)
    reader=PdfReader(pdf)
    assert reader.metadata.title=="[Participant A]"
    tx=json.loads(reader.attachments["transcript.json"][0])
    assert tx["messages"][1]["parts"]==[b]
    assert tx["messages"][0]["parts"][0]=="[Participant A] and [Participant A] [Social link]"
    assert set(reader.attachments)=={"images/asset-0001.png","transcript.json"}
    for key in reader.attachments:
        assert b"TestAlias" not in reader.attachments[key][0]
    image=Image.open(io.BytesIO(reader.attachments["images/asset-0001.png"][0]))
    assert image.getpixel((2,3))==(33,33,33,255) and image.getpixel((10,12))==(255,255,255,255)
    assert "fixture_9" not in reader.pages[0].extract_text()
    print("Privacy checks passed")
