"""Assemble index.html from the page template and the instruction data.

Usage:
  python3 tools/build.py <template.html> <base_isa.txt> <base_desc.txt> <gen_isa.txt> <gen_desc.txt> <out.html>

Data format (both *_isa.txt files):
  # <ExtId> | <title> | <note>                      starts an extension group
  <mnemonic> | <format> | <assembly syntax> | <spec>  one instruction
  @copy <ExtId> <mnemonic> ...                     reuse rows of an earlier group (e.g. Zbkb <- Zbb)

  <spec> lists the instruction fields (in any order):
    hi..lo=<value>[:caption]   fixed bits (value in 0x/0b/decimal)
    hi..lo:<label>             operand field (register / immediate / other)
    rd rs1 rs2 imm12 ...       shorthand operand fields (see ARGS in src/template.html)

*_desc.txt: one "<mnemonic>|<description>" per line.
"""
import re
import sys

tmpl_p, base_isa_p, base_desc_p, gen_isa_p, gen_desc_p, out_p = sys.argv[1:7]


def parse_groups(text):
    groups = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.startswith('#'):
            groups.append([line.strip(), []])
        else:
            groups[-1][1].append(line.rstrip())
    return groups


def mnem(line):
    return line.split('|', 1)[0].strip()


def gid(header):
    return header[1:].split('|')[0].strip()


groups = parse_groups(open(base_isa_p).read())
by_id = {gid(h): rows for h, rows in groups}
for hdr, rows in parse_groups(open(gen_isa_p).read()):
    resolved = []
    for row in rows:
        if row.startswith('@copy'):
            _, src, *names = row.split()
            for n in names:
                hit = [r for r in by_id[src] if mnem(r) == n]
                assert len(hit) == 1, ('@copy source not found', src, n)
                resolved.append(hit[0])
        else:
            resolved.append(row)
    groups.append([hdr, resolved])
    by_id[gid(hdr)] = resolved

ids = [gid(h) for h, _ in groups]
assert len(ids) == len(set(ids)), 'duplicate group ids'
isa = '\n'.join(h + '\n' + '\n'.join(rows) + '\n' for h, rows in groups)

desc = {}
for line in (open(base_desc_p).read() + '\n' + open(gen_desc_p).read()).splitlines():
    m = re.match(r'^([^|]+)\|(.*)$', line)
    if m and m[1].strip() not in desc:
        desc[m[1].strip()] = m[2].strip()
all_mn = {mnem(r) for _, rows in groups for r in rows}
missing = sorted(all_mn - set(desc))
assert not missing, ('instructions without description', missing)
assert not any('</script' in v for v in desc.values())
desc_txt = '\n'.join('%s|%s' % kv for kv in desc.items() if kv[0] in all_mn) + '\n'

t = open(tmpl_p).read()
tree = t[t.index('const TREE='):t.index('const LEAFLABEL')]
orphans = [i for i in ids if '"%s"' % i not in tree]
assert not orphans, ('groups missing from the sidebar TREE', orphans)
t = t.replace('<!--DESC-->', '<script id="desc" type="text/plain">\n' + desc_txt + '</script>')
t = t.replace('<!--ISA-->', '<script id="isa" type="text/plain">\n' + isa + '</script>')
open(out_p, 'w').write(t)
print('groups %d, instruction rows %d, unique mnemonics %d' % (len(groups), sum(len(r) for _, r in groups), len(all_mn)))
