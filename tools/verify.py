"""Cross-check the encodings in index.html against the RISC-V ISA manual PDFs.

Usage:
  python3 tools/verify.py index.html --unpriv riscv-unprivileged.pdf [--priv riscv-privileged.pdf]

Requires `pdftotext` (poppler). Checks performed:
  1. every instruction row covers each bit exactly once
  2. the instruction-set listing chapters (unprivileged "RV32/64G Instruction Set Listings",
     privileged "RISC-V Privileged Instruction Set Listings")
  3. per-instruction "Encoding" diagrams (Zicond, B, Zc*, scalar/vector crypto, ...);
     diagrams whose bit row wraps in the PDF text are accepted as an exact prefix
  4. vector instructions: funct6 per OPI/OPM/OPF column and the unary sub-codes, as
     transcribed from the "Vector Instruction Listing", and the load/store
     mop / lumop / sumop / width rules from the "Vector Loads and Stores" tables
Exit status is 1 if any mismatch is found.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

ARGS = {'rd': [(11, 7)], 'rs1': [(19, 15)], 'rs2': [(24, 20)], 'rs3': [(31, 27)], 'imm12': [(31, 20)], 'imm20': [(31, 12)],
        'jimm20': [(31, 31), (30, 21), (20, 20), (19, 12)], 'bimm12hi': [(31, 31), (30, 25)], 'bimm12lo': [(11, 8), (7, 7)],
        'imm12hi': [(31, 25)], 'imm12lo': [(11, 7)], 'shamt': [(24, 20)], 'uimm': [(19, 15)], 'csr': [(31, 20)],
        'rm': [(14, 12)], 'aq': [(26, 26)], 'rl': [(25, 25)], 'fm': [(31, 28)], 'pred': [(27, 24)], 'succ': [(23, 20)]}


def load_rows(html):
    s = open(html).read()
    isa = re.search(r'<script id="isa" type="text/plain">(.*?)</script>', s, re.S).group(1)
    rows, group = [], None
    for line in isa.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('#'):
            group = line[1:].split('|')[0].strip()
            continue
        mn, fmt, asm, spec = [x.strip() for x in line.split('|', 3)]
        fields = []
        for t in spec.split():
            if t in ARGS:
                fields += [(h, l, None) for h, l in ARGS[t]]
                continue
            m = re.match(r'^(\d+)(?:\.\.(\d+))?(?:=([0-9a-fx]+))?(?::.*)?$', t, re.I)
            h = int(m[1]); l = int(m[2]) if m[2] else h
            fields.append((h, l, int(m[3], 0) if m[3] else None))
        fields.sort(key=lambda f: -f[0])
        rows.append({'mn': mn, 'group': group, 'fields': fields})
    return rows


def fixed_pattern(row):
    return ''.join(format(v, '0%db' % (h - l + 1)) for h, l, v in row['fields'] if v is not None)


def fixed_map(row):
    return {(h, l): v for h, l, v in row['fields'] if v is not None}


def pdf_text(path):
    if path.endswith('.txt'):
        return open(path).read().split('\n')
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'out.txt')
        subprocess.run(['pdftotext', '-layout', path, out], check=True)
        return open(out).read().split('\n')


def chapter(lines, title):
    """Lines of the chapter whose heading line is 'Chapter N. <title>' (skipping the table of contents)."""
    starts = [i for i, l in enumerate(lines) if re.fullmatch(r'Chapter \d+\. ' + re.escape(title), l.strip())]
    if not starts:
        return []
    i = starts[0]
    j = next((k for k in range(i + 1, len(lines))
              if re.fullmatch(r'Chapter \d+\. .*', lines[k].strip()) and title not in lines[k]), len(lines))
    return lines[i:j]


def listing_patterns(lines):
    pats = {}
    for line in lines:
        toks = line.split()
        if len(toks) < 3 or not re.fullmatch(r'[A-Z][A-Z0-9.]*', toks[-1]):
            continue
        b = ''.join(t for t in toks[:-1] if re.fullmatch(r'[01]+', t))
        if b:
            pats.setdefault(toks[-1].lower(), b)
    return pats


def section_pattern(lines, mn):
    hits = [i for i, l in enumerate(lines) if re.match(r'^\s*\d+(\.\d+)+\.\s+' + re.escape(mn) + r'\s*$', l)]
    for i in reversed(hits):
        for k in range(i, min(i + 40, len(lines))):
            if lines[k].strip().startswith('Encoding'):
                rows = [l for l in lines[k + 1:k + 8] if l.strip()]
                for r in rows[1:4]:
                    p = ''.join(t for t in r.split() if re.fullmatch(r'[01]+', t))
                    if len(p) >= 4:
                        return p
                break
    return None


# funct6 values transcribed from "Vector Instruction Listing" (unprivileged manual, V chapter)
OPI = '''000000 vadd|000010 vsub|000011 vrsub|000100 vminu|000101 vmin|000110 vmaxu|000111 vmax|001001 vand|001010 vor|001011 vxor|
001100 vrgather|001110 vslideup|001110 vrgatherei16|001111 vslidedown|010000 vadc|010001 vmadc|010010 vsbc|010011 vmsbc|010111 vmerge|
010111 vmv|011000 vmseq|011001 vmsne|011010 vmsltu|011011 vmslt|011100 vmsleu|011101 vmsle|011110 vmsgtu|011111 vmsgt|100000 vsaddu|
100001 vsadd|100010 vssubu|100011 vssub|100101 vsll|100111 vsmul|100111 vmv1r|100111 vmv2r|100111 vmv4r|100111 vmv8r|101000 vsrl|
101001 vsra|101010 vssrl|101011 vssra|101100 vnsrl|101101 vnsra|101110 vnclipu|101111 vnclip|110000 vwredsumu|110001 vwredsum'''
OPM = '''000000 vredsum|000001 vredand|000010 vredor|000011 vredxor|000100 vredminu|000101 vredmin|000110 vredmaxu|000111 vredmax|
001000 vaaddu|001001 vaadd|001010 vasubu|001011 vasub|001110 vslide1up|001111 vslide1down|010000 vmv|010000 vcpop|010000 vfirst|
010010 vzext|010010 vsext|010100 vmsbf|010100 vmsof|010100 vmsif|010100 viota|010100 vid|010111 vcompress|011000 vmandn|011001 vmand|
011010 vmor|011011 vmxor|011100 vmorn|011101 vmnand|011110 vmnor|011111 vmxnor|100000 vdivu|100001 vdiv|100010 vremu|100011 vrem|
100100 vmulhu|100101 vmul|100110 vmulhsu|100111 vmulh|101001 vmadd|101011 vnmsub|101101 vmacc|101111 vnmsac|110000 vwaddu|110001 vwadd|
110010 vwsubu|110011 vwsub|110100 vwaddu.w|110101 vwadd.w|110110 vwsubu.w|110111 vwsub.w|111000 vwmulu|111010 vwmulsu|111011 vwmul|
111100 vwmaccu|111101 vwmacc|111110 vwmaccus|111111 vwmaccsu'''
OPF = '''000000 vfadd|000001 vfredusum|000010 vfsub|000011 vfredosum|000100 vfmin|000101 vfredmin|000110 vfmax|000111 vfredmax|001000 vfsgnj|
001001 vfsgnjn|001010 vfsgnjx|001110 vfslide1up|001111 vfslide1down|010000 vfmv|010010 vfcvt|010010 vfwcvt|010010 vfncvt|010011 vfsqrt|
010011 vfrsqrt7|010011 vfrec7|010011 vfclass|010111 vfmerge|010111 vfmv|011000 vmfeq|011001 vmfle|011011 vmflt|011100 vmfne|011101 vmfgt|
011111 vmfge|100000 vfdiv|100001 vfrdiv|100100 vfmul|100111 vfrsub|101000 vfmadd|101001 vfnmadd|101010 vfmsub|101011 vfnmsub|101100 vfmacc|
101101 vfnmacc|101110 vfmsac|101111 vfnmsac|110000 vfwadd|110001 vfwredusum|110010 vfwsub|110011 vfwredosum|110100 vfwadd.w|110110 vfwsub.w|
111000 vfwmul|111100 vfwmacc|111101 vfwnmacc|111110 vfwmsac|111111 vfwnmsac'''
SUB = {'vmv.s.x': ('vs2', 0), 'vmv.x.s': ('vs1', 0), 'vcpop.m': ('vs1', 16), 'vfirst.m': ('vs1', 17), 'vzext.vf8': ('vs1', 2),
       'vsext.vf8': ('vs1', 3), 'vzext.vf4': ('vs1', 4), 'vsext.vf4': ('vs1', 5), 'vzext.vf2': ('vs1', 6), 'vsext.vf2': ('vs1', 7),
       'vfmv.s.f': ('vs2', 0), 'vfmv.f.s': ('vs1', 0), 'vfcvt.xu.f.v': ('vs1', 0), 'vfcvt.x.f.v': ('vs1', 1), 'vfcvt.f.xu.v': ('vs1', 2),
       'vfcvt.f.x.v': ('vs1', 3), 'vfcvt.rtz.xu.f.v': ('vs1', 6), 'vfcvt.rtz.x.f.v': ('vs1', 7), 'vfwcvt.xu.f.v': ('vs1', 8),
       'vfwcvt.x.f.v': ('vs1', 9), 'vfwcvt.f.xu.v': ('vs1', 10), 'vfwcvt.f.x.v': ('vs1', 11), 'vfwcvt.f.f.v': ('vs1', 12),
       'vfwcvt.rtz.xu.f.v': ('vs1', 14), 'vfwcvt.rtz.x.f.v': ('vs1', 15)}
FUNCT6 = {}
for cat, src in (('I', OPI), ('M', OPM), ('F', OPF)):
    for e in src.replace('\n', '').split('|'):
        f6, b = e.split()
        FUNCT6.setdefault((cat, b), set()).add(int(f6, 2))
CAT = {0: 'I', 3: 'I', 4: 'I', 2: 'M', 6: 'M', 1: 'F', 5: 'F'}
EEW = {8: 0, 16: 5, 32: 6, 64: 7}


def check_vector(row):
    """Return None if not applicable, True if consistent, or an error string."""
    if row['group'] != 'V':
        return None
    fx, mn = fixed_map(row), row['mn']
    op = fx.get((6, 0))
    if op in (0x07, 0x27):
        exp = {(28, 28): 0}
        m = re.fullmatch(r'v[ls](\d)re?(\d+)?r?\.v', mn)
        if m:
            exp.update({(31, 29): int(m[1]) - 1, (27, 26): 0, (24, 20): 8, (25, 25): 1, (14, 12): EEW[int(m[2] or 8)]})
        elif mn in ('vlm.v', 'vsm.v'):
            exp.update({(31, 29): 0, (27, 26): 0, (24, 20): 11, (25, 25): 1, (14, 12): 0})
        else:
            m = re.fullmatch(r'v[ls](e|se|uxei|oxei)(\d+)(ff)?\.v', mn)
            exp[(27, 26)] = {'e': 0, 'uxei': 1, 'se': 2, 'oxei': 3}[m[1]]
            exp[(14, 12)] = EEW[int(m[2])]
            if m[1] == 'e':
                exp[(24, 20)] = 16 if m[3] else 0
        errs = [(k, fx.get(k), v) for k, v in exp.items() if fx.get(k) != v]
        return True if not errs else 'load/store fields %r' % errs
    f3 = fx.get((14, 12))
    if f3 == 7:
        return None  # vset{i}vl{i}
    base, _, form = mn.partition('.')
    key = base + ('.w' if form.startswith('w') and base in ('vwaddu', 'vwadd', 'vwsubu', 'vwsub', 'vfwadd', 'vfwsub') else '')
    exp, got = FUNCT6.get((CAT[f3], key)), fx.get((31, 26))
    if exp is None or got not in exp:
        return 'funct6 %s not in listing for %s/%s' % (got, CAT[f3], key)
    if mn in SUB:
        fld, v = SUB[mn]
        if fx.get((19, 15) if fld == 'vs1' else (24, 20)) != v:
            return 'unary sub-code %s != %d' % (fld, v)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('html')
    ap.add_argument('--unpriv', required=True, help='riscv-unprivileged.pdf (or pdftotext -layout output)')
    ap.add_argument('--priv', help='riscv-privileged.pdf (or pdftotext -layout output)')
    a = ap.parse_args()

    rows = load_rows(a.html)
    problems = []
    for r in rows:
        w = r['fields'][0][0] + 1
        cov = [0] * w
        for h, l, _ in r['fields']:
            for b in range(l, h + 1):
                cov[b] += 1
        if cov != [1] * w:
            problems.append('%s: bit coverage %r' % (r['mn'], cov))

    unpriv = pdf_text(a.unpriv)
    listing = listing_patterns(chapter(unpriv, 'RV32/64G Instruction Set Listings'))
    if a.priv:
        listing.update(listing_patterns(chapter(pdf_text(a.priv), 'RISC-V Privileged Instruction Set Listings')))
    stats = {'listing': 0, 'diagram': 0, 'diagram (wrapped prefix)': 0, 'vector rules': 0}
    covered = set()
    for r in rows:
        mn, pat = r['mn'], fixed_pattern(r)
        if mn in listing:
            if listing[mn] == pat:
                stats['listing'] += 1; covered.add(mn)
            else:
                problems.append('%s: listing %s, page %s' % (mn, listing[mn], pat))
            continue
        p = section_pattern(unpriv, mn)
        if p:
            if p == pat:
                stats['diagram'] += 1; covered.add(mn)
            elif pat.startswith(p):
                stats['diagram (wrapped prefix)'] += 1; covered.add(mn)
            else:
                problems.append('%s: encoding diagram %s, page %s' % (mn, p, pat))
            continue
        v = check_vector(r)
        if v is True:
            stats['vector rules'] += 1; covered.add(mn)
        elif v:
            problems.append('%s: %s' % (mn, v))

    uniq = {r['mn'] for r in rows}
    print('instruction rows %d (unique mnemonics %d)' % (len(rows), len(uniq)))
    for k, v in stats.items():
        print('  matched via %-24s %d' % (k + ':', v))
    rest = sorted(uniq - covered)
    print('  not covered by a textual PDF encoding: %d' % len(rest))
    if rest:
        print('   ', ' '.join(rest))
    if problems:
        print('PROBLEMS (%d):' % len(problems))
        for p in problems:
            print('  ' + p)
        sys.exit(1)
    print('no mismatches')


if __name__ == '__main__':
    main()
