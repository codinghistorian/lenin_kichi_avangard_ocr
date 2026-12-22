"""Locate differences between independent transcripts, with printed line numbers."""
import argparse
import difflib
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("page")
parser.add_argument("--clean",action="store_true",help="hide spacing and typographic-width differences")
parser.add_argument("--from-pass",default="a",choices=['a','b','final'])
parser.add_argument("--to-pass",default="b",choices=['a','b','final'])
args = parser.parse_args()
if not re.fullmatch(r"(seonbong|lenin_kichi)-[0-9-]+(?:-f[0-9]+)?",args.page):
    parser.error("expected a page id")
base = root / 'reviews' / args.page
def read(k,fn):
    s = (base/k/fn).read_text().removesuffix('\n')
    lines = s.split('\n')
    if args.clean:
        return [re.sub(r"\s+", "", t.translate(str.maketrans("，！？：％（）．；",",!?:%().;"))) for t in lines]
    return lines
for file in sorted((base/args.from_pass).glob('*.txt')):
    if not (base/args.to_pass/file.name).exists():
        print(file.stem,'missing other pass')
        continue
    a,b=(read(k,file.name) for k in [args.from_pass, args.to_pass])
    if a==b:
        continue
    print(file.stem, len(a), len(b))
    if len(a)!=len(b):
        print('\n'.join(difflib.unified_diff(a,b,n=0,lineterm='')))
    else:
        for i,(l,r) in enumerate(zip(a,b),1):
            if l!=r:
                print('%2d'%i,l,'|',r)
