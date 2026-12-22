"""Compare paired visual readings without treating either as ground truth."""
from collections import Counter
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
TYPOGRAPHY = str.maketrans("，！？：％（）．；｡", ",!?:%().;。")


def distance(a, b):
    """Levenshtein distance between two strings of Unicode code points."""
    if a == b:
        return 0
    # Long article columns often disagree at just one or two characters.
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    a, b = a[start:], b[start:]
    end = 0
    while end < min(len(a), len(b)) and a[-end-1] == b[-end-1]:
        end += 1
    if end:
        a, b = a[:-end], b[:-end]
    if len(a) > len(b):
        a, b = b, a
    if not a:
        return len(b)
    prior = list(range(len(a) + 1))
    for i, v in enumerate(b, start=1):
        row = [i]
        for j, u in enumerate(a):
            row.append(min(prior[j+1]+1, row[j]+1, prior[j]+(v != u)))
        prior = row
    return prior[-1]


def comparison(text):
    # Never change the source transcription. A tentative glyph contributes its
    # proposed reading, while an unknown span contributes a single placeholder.
    text = re.sub(r'⟦([^⟦⟧\n]+)\?⟧',r'\1',text)
    return ''.join(text.replace('⟦?⟧','?').replace('⟦…⟧','…').translate(TYPOGRAPHY).split())


def measure(page):
    stats = Counter()
    folder = ROOT / 'reviews' / page['id']
    for region in page['regions']:
        filename = region['id'] + '.txt'
        a,b = [(folder/pass_id/filename).read_text('utf-8').removesuffix('\n') for pass_id in ('a','b')]
        stats['regions'] += 1
        stats['different'] += int(a!=b)
        stats['lines'] += len(region['text'].splitlines())
        stats['markers'] += len(region['marks'])
        a, b = comparison(a), comparison(b)
        stats['edits'] += distance(a, b)
        stats['denominator'] += max(len(a), len(b))
    return stats


def main():
    inventory = json.loads((ROOT/'reports/inventory.json').read_text('utf-8'))
    lines = ['# Double-reading comparison','',
             'Counts cover pages with a current coverage check. Differences show how often the '
             'two initial readings diverged. Neither is a verified reference, so this cannot establish accuracy.', '',
             '| File | Regions | Different | Printed lines | Marks in final | Edits / length | Edit share |',
             '|---|---:|---:|---:|---:|---:|---:|']
    total = Counter()
    def add(title, s):
        rate = s['edits']/s['denominator'] if s['denominator'] else 0
        lines.append(f"| {title} | {s['regions']} | {s['different']} | {s['lines']} | {s['markers']} | "
                     f"{s['edits']} / {s['denominator']} | {rate:.2%} |")
    for frame in inventory['frames']:
        if frame['status']!='reviewed':
            continue
        key = frame['id']
        paper,year = key.split('-')[:2]
        obj = json.loads((ROOT/f'ocr/{paper}/{year}/{key}.json').read_text('utf-8'))
        stats = measure(obj)
        total.update(stats)
        add(key,stats)
    add('**Total**',total)
    lines += ['', '**Different** counts any change within a region, including spacing, line divisions and punctuation. '
              '**Printed lines** counts lines of transcribed text within regions, including separate masthead blocks. '
              '**Marks** counts tentative and unreadable readings in the reconciled text.', '',
              'For the edit comparison only, whitespace is removed and equivalent punctuation widths are aligned. '
              'Tentative readings contribute the proposed text and each unknown marker contributes one symbol. '
              'Edits are the sum of character insertions, deletions and substitutions in a minimum edit alignment '
              'of each pair. The denominator sums the longer reading length in each region. These adjustments do '
              'not change the archival text.', '']
    (ROOT/'reports/comparison.md').write_text('\n'.join(lines),encoding='utf-8')


if __name__=='__main__':
    main()
