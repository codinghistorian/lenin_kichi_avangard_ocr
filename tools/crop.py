"""Show only released scan pixels. Boxes are given in original image coordinates."""
import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path
import re
from PIL import Image, ImageOps

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("page")
parser.add_argument("box", nargs="*", type=int, help="x y width height")
parser.add_argument("--region")
parser.add_argument("--max",type=int,default=1800,help="longest side of overview")
parser.add_argument("--scale",type=float,default=1,help="magnification for a box")
parser.add_argument("--pad",type=int,default=0)
parser.add_argument("--output",type=Path)
parser.add_argument("--contrast",action="store_true")
parser.add_argument("--uncovered",action="store_true",
                    help="mask all layout rectangles to inspect margins and gutters")
args = parser.parse_args()
if not re.fullmatch(r"(seonbong|lenin_kichi)-[0-9-]+(?:-f[0-9]+)?",args.page):
    parser.error("expected a release id")
record = json.loads((root/f"reports/releases/{args.page}.json").read_text())
path = root/f"reviewed/{args.page}.png"
if path.is_symlink() or path.parent.is_symlink():
    parser.error("unexpected path")
raw = path.read_bytes()
if hashlib.sha256(raw).hexdigest() != record["image_sha256"]:
    parser.error("reviewed image changed")
im = Image.open(BytesIO(raw), formats=['PNG'])
if args.uncovered:
    if args.region:
        parser.error("use a box or overview for uncovered areas")
    layout = json.loads((root/f"reviews/{args.page}/layout.json").read_text())
    for region in layout:
        x,y,w,h = region["bbox"]
        if not (0 <= x < x+w <= im.width and 0 <= y < y+h <= im.height):
            parser.error("box outside raster")
        im.paste(255 if im.mode != "RGB" else (255,255,255), (x,y,x+w,y+h))
if args.region:
    layout = json.loads((root/f"reviews/{args.page}/layout.json").read_text())
    args.box = next(r['bbox'] for r in layout if r['id']==args.region)
if args.box:
    x,y,w,h=args.box
    p=args.pad
    im=im.crop((max(0,x-p),max(0,y-p),min(im.width,x+w+p),min(im.height,y+h+p)))
im=im.convert('L')
if args.contrast:
    im=ImageOps.autocontrast(im,cutoff=1)
if args.box:
    if args.scale != 1:
        im=im.resize((round(im.width*args.scale),round(im.height*args.scale)), Image.Resampling.LANCZOS)
else:
    im.thumbnail((args.max,args.max),Image.Resampling.LANCZOS)
out = args.output or root/f".work/{args.page}-{args.region or 'preview'}.png"
out.parent.mkdir(parents=True,exist_ok=True)
im.save(out)
print(out)
