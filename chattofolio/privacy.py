"""Prepare reviewed static chat assets. Keep the review file local and private."""
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

# Backstop for common forms. The reviewer supplies display names, ambiguous
# handles, other networks and identifying URLs using exact spans.
marker = re.compile(
    r"(?<![\w@])@[\w]+(?:[.-][\w]+)*(?:@[\w.-]+)?"
    r"|(?<![\w.])(?:https?://)?(?:[\w-]+\.)*(?:twitter\.com|x\.com|t\.co|"
    r"instagram\.com|threads\.net|tiktok\.com|facebook\.com|bsky\.app|"
    r"linkedin\.com|reddit\.com|youtu\.be|youtube\.com|mastodon\.social)"
    r"/[^\s<>\"\[\]()]*[^\s<>\"\[\]().,;:!?]", re.I)
def digest(b):
    return hashlib.sha256(b).hexdigest()

def redact(value, spans):
    # Offsets are Unicode code points. Replace only confirmed occurrences.
    out, last = [], 0
    for start, end, label in spans:
        if not (last <= start < end <= len(value)) or not re.fullmatch(
                r"Participant [A-Z]+|Social link|Account|The poster", label):
            raise ValueError("Invalid review span or alias")
        out += [value[last:start], "[" + label + "]"]
        last = end
    return "".join(out) + value[last:]

def prepare(source, review, target):
    raw = source.read_bytes()
    r = json.loads(review.read_bytes())
    if r.get("reviewed") is not True or r.get("source_sha256") != digest(raw):
        raise ValueError("Missing or stale review")
    data = json.loads(raw)
    if set(data) != {"title","turns","visuals","messages","complete"}:
        raise ValueError("Check transcript fields")
    if data["complete"] is not True or not data["messages"] or len(data["messages"]) != data["turns"]:
        raise ValueError("Incomplete transcript")
    edits, masks = dict(r["text"]), dict(r["images"])
    data["title"] = redact(data["title"], edits.pop("title", []))
    files = {}
    strings = [data["title"]]
    for i, m in enumerate(data["messages"]):
        if set(m) != {"role","parts"} or m["role"] not in ("assistant","user") or not m["parts"]:
            raise ValueError("Check message")
        for j, part in enumerate(m["parts"]):
            key = f"{i}.{j}"
            if isinstance(part, str):
                m["parts"][j] = redact(part, edits.pop(key, []))
                continue
            name = part["image"]
            path = source.parent / name
            if path.resolve().parent != source.resolve().parent or Path(name).name != name:
                raise ValueError("Invalid asset path")
            content = path.read_bytes()
            if digest(content) != part["sha256"]:
                raise ValueError("Asset changed")
            boxes = masks.pop(key)
            with Image.open(io.BytesIO(content)) as original:
                if getattr(original,"is_animated",False):
                    raise ValueError("Use reviewed all-frame workflow")
                if boxes is None:
                    if original.format not in ("PNG","JPEG"):
                        raise ValueError("Review static format")
                    ext = "png" if original.format == "PNG" else "jpg"
                else:
                    im = ImageOps.exif_transpose(original).convert("RGBA")
                    draw = ImageDraw.Draw(im)
                    for x,y,right,bottom in boxes:
                        if not (0 <= x < right <= im.width and 0 <= y < bottom <= im.height):
                            raise ValueError("Invalid mask")
                        draw.rectangle((x,y,right-1,bottom-1), fill=(33,33,33,255))
                    clean = Image.frombytes("RGBA", im.size, im.tobytes())
                    buf = io.BytesIO()
                    clean.save(buf,format="PNG")
                    content, ext = buf.getvalue(), "png"
            safe = f"asset-{len(files)+1:04d}.{ext}"
            files[safe] = content
            m["parts"][j] = {"image":safe,"sha256":digest(content)}
        strings.append("".join(x for x in m["parts"] if isinstance(x,str)))
    if masks or edits or len(files) != data["visuals"]:
        raise ValueError("Review coverage mismatch")
    for s in strings:
        for hit in marker.finditer(s):
            if hit.group() not in r.get("verified_non_social", []):
                raise ValueError("Review remaining mention or social URL")
    target.mkdir(mode=0o700, exist_ok=False)
    for name,b in files.items():
        (target/name).write_bytes(b)
    (target/"transcript.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")

if __name__ == "__main__":
    prepare(*map(Path,sys.argv[1:4]))
