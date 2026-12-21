"""Generate ISA data lines + descriptions for the extensions not yet on the page.

Usage: python3 -I gen.py <riscv-opcodes/extensions dir> <out dir>
Writes <out>/new_isa.txt (group blocks) and <out>/new_desc.txt (mn|desc).
Encodings are taken from riscv-opcodes; assembly syntax and descriptions are
written here (by hand for scalar instructions, rule-based for vector ones).
"""
import os, re, sys

EXT, OUT = sys.argv[1], sys.argv[2]

# --------------------------------------------------------------------------
# riscv-opcodes parsing
# --------------------------------------------------------------------------
def read_ext(name):
    """Return {mn: [tokens]} for real instructions and $import lines (resolved)."""
    res = {}
    for raw in open(os.path.join(EXT, name)):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        if line.startswith('$import'):
            src, mn = line.split()[1].split('::')
            res[mn] = read_ext(src)[mn]
            continue
        if line.startswith('$pseudo_op'):
            toks = line.split()
            res['$' + toks[2]] = toks[3:]          # keep pseudo ops addressable
            continue
        toks = line.split()
        res[toks[0]] = toks[1:]
    return res

# riscv-opcodes argument -> list of (hi, lo, label)
ARGMAP = {
    'rd': [(11, 7, 'rd')], 'rd_n0': [(11, 7, 'rd')], 'rs1': [(19, 15, 'rs1')], 'rs2': [(24, 20, 'rs2')],
    'rs3': [(31, 27, 'rs3')], 'rm': [(14, 12, 'rm')], 'aq': [(26, 26, 'aq')], 'rl': [(25, 25, 'rl')],
    'imm12': [(31, 20, 'imm[11:0]')], 'imm20': [(31, 12, 'imm[31:12]')],
    'imm12hi': [(31, 25, 'imm[11:5]')], 'imm12lo': [(11, 7, 'imm[4:0]')],
    'shamtw': [(24, 20, 'shamt')], 'bs': [(31, 30, 'bs')],
    'rd_e': [(11, 8, 'rd[4:1]')], 'rs2_e': [(24, 21, 'rs2[4:1]')],
    'mop_r_t_30': [(30, 30, 'n[4]')], 'mop_r_t_27_26': [(27, 26, 'n[3:2]')], 'mop_r_t_21_20': [(21, 20, 'n[1:0]')],
    'mop_rr_t_30': [(30, 30, 'n[2]')], 'mop_rr_t_27_26': [(27, 26, 'n[1:0]')],
    'c_mop_t': [(10, 8, 'n[3:1]')],
    # vector
    'vd': [(11, 7, 'vd')], 'vs3': [(11, 7, 'vs3')], 'vs1': [(19, 15, 'vs1')], 'vs2': [(24, 20, 'vs2')],
    'vm': [(25, 25, 'vm')], 'nf': [(31, 29, 'nf')], 'simm5': [(19, 15, 'simm5')],
    'zimm5': [(19, 15, 'uimm[4:0]')], 'zimm10': [(29, 20, 'vtypei')], 'zimm11': [(30, 20, 'vtypei')],
    'zimm6hi': [(26, 26, 'uimm[5]')], 'zimm6lo': [(19, 15, 'uimm[4:0]')],
    # compressed
    'rd_p': [(4, 2, "rd'")], 'rs1_p': [(9, 7, "rs1'")], 'rs2_p': [(4, 2, "rs2'")],
    'rd_rs1_p': [(9, 7, "rd'/rs1'")], 'c_uimm2': [(6, 5, 'uimm[0|1]')], 'c_uimm1': [(5, 5, 'uimm[1]')],
    'c_rlist': [(7, 4, 'rlist')], 'c_spimm': [(3, 2, 'spimm[5:4]')], 'c_index': [(9, 2, 'index')],
    'c_sreg1': [(9, 7, "r1s'")], 'c_sreg2': [(4, 2, "r2s'")],
}
# fixed-field ranges that get merged when adjacent (riscv-opcodes splits some of them)
MERGE = {(6, 0), (31, 27), (31, 26), (31, 25)}
MERGE16 = {(15, 13), (15, 10), (12, 10)}

def num(v):
    v = v.strip()
    return int(v, 2) if v.startswith('0b') else int(v, 0)

def to_fields(toks, rename=None, merge=None):
    """riscv-opcodes tokens -> list of field dicts (hi, lo, value|label)."""
    rename = rename or {}
    fields = []
    for t in toks:
        m = re.fullmatch(r'(\d+)(?:\.\.(\d+))?=(\S+)', t)
        if m:
            hi = int(m[1]); lo = int(m[2]) if m[2] else hi
            fields.append({'hi': hi, 'lo': lo, 'v': num(m[3])})
            continue
        if '=' in t:        # e.g. rs2=rs1 in pseudo ops
            continue
        if t in rename:
            for hi, lo, lab in rename[t]:
                fields.append({'hi': hi, 'lo': lo, 'l': lab})
            continue
        if t not in ARGMAP:
            raise SystemExit('unknown arg ' + t)
        for hi, lo, lab in ARGMAP[t]:
            fields.append({'hi': hi, 'lo': lo, 'l': lab})
    fields.sort(key=lambda f: -f['hi'])
    # merge runs of adjacent fixed fields whose combined range is a well-known field
    if merge is None:
        merge = MERGE16 if fields[0]['hi'] == 15 else MERGE
    changed = True
    while changed:
        changed = False
        for i in range(len(fields)):
            for j in range(len(fields) - 1, i, -1):
                run = fields[i:j + 1]
                if all('v' in f for f in run) and all(run[k]['lo'] == run[k + 1]['hi'] + 1 for k in range(len(run) - 1)) \
                        and (run[0]['hi'], run[-1]['lo']) in merge:
                    v = 0
                    for f in run:
                        v = (v << (f['hi'] - f['lo'] + 1)) | f['v']
                    fields[i:j + 1] = [{'hi': run[0]['hi'], 'lo': run[-1]['lo'], 'v': v}]
                    changed = True
                    break
            if changed:
                break
    width = fields[0]['hi'] + 1
    cov = [0] * width
    for f in fields:
        for b in range(f['lo'], f['hi'] + 1):
            cov[b] += 1
    if cov != [1] * width:
        raise SystemExit('coverage error %r' % toks)
    return fields

def spec(fields, caps=None):
    caps = caps or {}
    out = []
    for f in fields:
        rng = '%d' % f['hi'] if f['hi'] == f['lo'] else '%d..%d' % (f['hi'], f['lo'])
        if 'v' in f:
            c = caps.get(rng)
            out.append('%s=0x%x%s' % (rng, f['v'], (':' + c) if c else ''))
        else:
            out.append('%s:%s' % (rng, f['l']))
    return ' '.join(out)

def opcode_of(fields):
    for f in fields:
        if f['hi'] == 6 and f['lo'] == 0 and 'v' in f:
            return f['v']
    return None

def fval(fields, hi, lo):
    for f in fields:
        if f['hi'] == hi and f['lo'] == lo and 'v' in f:
            return f['v']
    return None

def fmt_of(fields, toks):
    if len(fields) and fields[0]['hi'] == 15:
        return 'C'
    a = set(t for t in toks if '=' not in t)
    if 'rs3' in a: return 'R4'
    if 'jimm20' in a: return 'J'
    if 'imm20' in a: return 'U'
    if 'imm12hi' in a: return 'S'
    if 'imm12' in a or 'csr' in a: return 'I'
    return 'R'

# --------------------------------------------------------------------------
# groups to emit:  (id, title, note, [(source file, [mnemonics] or None=all)])
# --------------------------------------------------------------------------
lines, descs = [], {}

def group(gid, title, note):
    lines.append('')
    lines.append('# %s | %s | %s' % (gid, title, note))

def emit(mn, fmt, asm, fields, caps=None, desc=None, show=None):
    lines.append('%-14s|%s|%s|%s' % (show or mn, fmt, asm, spec(fields, caps)))
    if desc:
        descs[show or mn] = desc

# ---------------- scalar metadata: asm syntax + description ----------------
S = {}
def s(mn, asm, desc): S[mn] = (asm, desc)

# Zihintntl (HINTs encoded as ADD / C.ADD with rd=x0)
for n, d in [('p1', 'the innermost private cache level'), ('pall', 'all private cache levels'),
             ('s1', 'the innermost shared cache level'), ('all', 'all cache levels')]:
    s('ntl.' + n, 'ntl.' + n, 'Non-temporal locality hint (add x0, x0, x%s): the following memory access is unlikely to be reused soon in %s.' % ({'p1': 2, 'pall': 3, 's1': 4, 'all': 5}[n], d))
    s('c.ntl.' + n, 'c.ntl.' + n, 'Compressed non-temporal locality hint (c.add x0, x%s): the following memory access is unlikely to be reused soon in %s.' % ({'p1': 2, 'pall': 3, 's1': 4, 'all': 5}[n], d))
# Zimop / Zcmop
s('mop.r.N', 'mop.r.n rd, rs1', 'May-be-operation (32 encodings, n = 0..31): writes 0 to rd unless redefined by a later extension (e.g. Zicfiss uses some of them).')
s('mop.rr.N', 'mop.rr.n rd, rs1, rs2', 'May-be-operation with two sources (8 encodings, n = 0..7): writes 0 to rd unless redefined by a later extension.')
s('c.mop.N', 'c.mop.n', 'Compressed may-be-operation (n = 1, 3, …, 15): executes as a no-op unless redefined by a later extension (e.g. c.sspush).')
# CMO
s('cbo.clean', 'cbo.clean (rs1)', 'Cache-block clean: writes back the cache block containing the address in rs1 if it is dirty (Zicbom).')
s('cbo.flush', 'cbo.flush (rs1)', 'Cache-block flush: writes back (if dirty) and then invalidates the cache block containing the address in rs1 (Zicbom).')
s('cbo.inval', 'cbo.inval (rs1)', 'Cache-block invalidate: invalidates the cache block containing the address in rs1 without writing it back (may be treated as flush) (Zicbom).')
s('cbo.zero', 'cbo.zero (rs1)', 'Cache-block zero: stores zeros to the whole cache block containing the address in rs1 (Zicboz).')
s('prefetch.i', 'prefetch.i offset(rs1)', 'Prefetch hint for an instruction fetch from rs1 + offset (offset multiple of 32). Encoded as ori x0 (Zicbop).')
s('prefetch.r', 'prefetch.r offset(rs1)', 'Prefetch hint for a data read from rs1 + offset (offset multiple of 32). Encoded as ori x0 (Zicbop).')
s('prefetch.w', 'prefetch.w offset(rs1)', 'Prefetch hint for a data write to rs1 + offset (offset multiple of 32). Encoded as ori x0 (Zicbop).')
# CFI
s('lpad', 'lpad label', 'Landing pad (auipc x0, label): marks a valid target of an indirect jump; with forward-edge CFI active, the 20-bit label must match x7[31:12] unless it is 0.')
s('sspush.x1', 'sspush x1', 'Push the return address in x1 onto the shadow stack: ssp -= 4; M[ssp] = x1.')
s('sspush.x5', 'sspush x5', 'Push the alternate link register x5 onto the shadow stack: ssp -= 4; M[ssp] = x5.')
s('sspopchk.x1', 'sspopchk x1', 'Pop the shadow stack and check: t = M[ssp]; ssp += 4; raise a software-check exception if t != x1.')
s('sspopchk.x5', 'sspopchk x5', 'Pop the shadow stack and check: t = M[ssp]; ssp += 4; raise a software-check exception if t != x5.')
s('ssrdp', 'ssrdp rd', 'Read the shadow-stack pointer: rd = ssp (rd = 0 if shadow stacks are not active).')
s('ssamoswap.w', 'ssamoswap.w rd, rs2, (rs1)', 'Atomic swap on shadow-stack memory: t = M[rs1]; M[rs1] = rs2; rd = t. Faults unless the page is a shadow-stack page.')
s('c.sspush.x1', 'c.sspush x1', 'Compressed sspush x1: push x1 onto the shadow stack.')
s('c.sspopchk.x5', 'c.sspopchk x5', 'Compressed sspopchk x5: pop the shadow stack and check it against x5.')
# Zilsd / Zclsd
s('ld', 'ld rd, offset(rs1)', 'Load doubleword into an even/odd register pair (RV32 Zilsd): {rd+1, rd} = M[rs1 + sext(offset)][63:0]; rd must be even.')
s('sd', 'sd rs2, offset(rs1)', 'Store doubleword from an even/odd register pair (RV32 Zilsd): M[rs1 + sext(offset)] = {rs2+1, rs2}; rs2 must be even.')
s('c.ld', "c.ld rd', uimm(rs1')", "Compressed ld into an even register pair (Zclsd); offset is a multiple of 8. Reuses the c.flw encoding.")
s('c.sd', "c.sd rs2', uimm(rs1')", "Compressed sd from an even register pair (Zclsd); offset is a multiple of 8. Reuses the c.fsw encoding.")
s('c.ldsp', 'c.ldsp rd, uimm(sp)', 'Compressed stack-relative ld into an even register pair (Zclsd); offset is a multiple of 8. Reuses the c.flwsp encoding.')
s('c.sdsp', 'c.sdsp rs2, uimm(sp)', 'Compressed stack-relative sd from an even register pair (Zclsd); offset is a multiple of 8. Reuses the c.fswsp encoding.')
# Zawrs
s('wrs.nto', 'wrs.nto', 'Wait on reservation set, no timeout: stall until the reservation set by a prior lr.w is invalidated (or an interrupt is pending).')
s('wrs.sto', 'wrs.sto', 'Wait on reservation set with a short, implementation-defined timeout.')
# Zacas / Zabha
s('amocas.w', 'amocas.w rd, rs2, (rs1)', 'Atomic compare-and-swap word: t = M[rs1]; if (t == rd) M[rs1] = rs2; rd = t.')
s('amocas.d', 'amocas.d rd, rs2, (rs1)', 'Atomic compare-and-swap doubleword on RV32, using even/odd register pairs: compares {rd+1, rd} and stores {rs2+1, rs2}.')
for w, wn in (('b', 'byte'), ('h', 'halfword')):
    for op, d in (('swap', 'swap: t = M[rs1]; M[rs1] = rs2'), ('add', 'add: t = M[rs1]; M[rs1] = t + rs2'),
                  ('xor', 'XOR: t = M[rs1]; M[rs1] = t ^ rs2'), ('and', 'AND: t = M[rs1]; M[rs1] = t & rs2'),
                  ('or', 'OR: t = M[rs1]; M[rs1] = t | rs2'), ('min', 'signed minimum: t = M[rs1]; M[rs1] = min(t, rs2)'),
                  ('max', 'signed maximum: t = M[rs1]; M[rs1] = max(t, rs2)'),
                  ('minu', 'unsigned minimum: t = M[rs1]; M[rs1] = minu(t, rs2)'),
                  ('maxu', 'unsigned maximum: t = M[rs1]; M[rs1] = maxu(t, rs2)')):
        s('amo%s.%s' % (op, w), 'amo%s.%s rd, rs2, (rs1)' % (op, w),
          'Atomic %s %s; rd = sext(t). One atomic operation on a %s.' % (wn, d, wn))
    s('amocas.' + w, 'amocas.%s rd, rs2, (rs1)' % w, 'Atomic compare-and-swap %s: t = M[rs1]; if (t == rd[%s]) M[rs1] = rs2; rd = sext(t).' % (wn, '7:0' if w == 'b' else '15:0'))
# Zalasr
for w, wn in (('b', 'byte'), ('h', 'halfword'), ('w', 'word')):
    s('l%s.aq' % w, 'l%s.aq rd, (rs1)' % w, 'Load-acquire %s: rd = %sM[rs1]; later memory accesses cannot be performed before this load.' % (wn, '' if w == 'w' else 'sext '))
    s('s%s.rl' % w, 's%s.rl rs2, (rs1)' % w, 'Store-release %s: M[rs1] = rs2; earlier memory accesses are performed before this store.' % wn)
# Zcb
s('c.lbu', "c.lbu rd', uimm(rs1')", "Expands to lbu rd', uimm(rs1') (uimm 0..3).")
s('c.lhu', "c.lhu rd', uimm(rs1')", "Expands to lhu rd', uimm(rs1') (uimm 0 or 2).")
s('c.lh', "c.lh rd', uimm(rs1')", "Expands to lh rd', uimm(rs1') (uimm 0 or 2).")
s('c.sb', "c.sb rs2', uimm(rs1')", "Expands to sb rs2', uimm(rs1') (uimm 0..3).")
s('c.sh', "c.sh rs2', uimm(rs1')", "Expands to sh rs2', uimm(rs1') (uimm 0 or 2).")
s('c.zext.b', "c.zext.b rd'", "Expands to andi rd', rd', 0xff.")
s('c.sext.b', "c.sext.b rd'", "Expands to sext.b rd', rd' (requires Zbb).")
s('c.zext.h', "c.zext.h rd'", "Expands to zext.h rd', rd' (requires Zbb).")
s('c.sext.h', "c.sext.h rd'", "Expands to sext.h rd', rd' (requires Zbb).")
s('c.not', "c.not rd'", "Expands to xori rd', rd', -1.")
s('c.mul', "c.mul rd', rs2'", "Expands to mul rd', rd', rs2' (requires M or Zmmul).")
# Zcmp / Zcmt
s('cm.push', 'cm.push {reg_list}, -stack_adj', 'Push ra and s0..sN (rlist) onto the stack and allocate a stack frame: sp -= stack_adj (multiple of 16, plus spimm × 16).')
s('cm.pop', 'cm.pop {reg_list}, stack_adj', 'Pop ra and s0..sN (rlist) from the stack and deallocate the stack frame.')
s('cm.popret', 'cm.popret {reg_list}, stack_adj', 'Like cm.pop, then return (jalr x0, 0(ra)).')
s('cm.popretz', 'cm.popretz {reg_list}, stack_adj', 'Like cm.pop, then set a0 = 0 and return (jalr x0, 0(ra)).')
s('cm.mvsa01', "cm.mvsa01 r1s', r2s'", "Move a0 and a1 into two s-registers: r1s' = a0; r2s' = a1 (r1s' ≠ r2s').")
s('cm.mva01s', "cm.mva01s r1s', r2s'", "Move two s-registers into a0 and a1: a0 = r1s'; a1 = r2s'.")
s('cm.jt', 'cm.jt index', 'Table jump (index < 32): pc = M[jvt.base + index × 4]; no link. Same encoding space as cm.jalt.')
s('cm.jalt', 'cm.jalt index', 'Table jump and link (index ≥ 32): ra = pc + 2; pc = M[jvt.base + index × 4].')
# Zbkb / Zbkx
s('pack', 'pack rd, rs1, rs2', 'Pack low halves: rd = {rs2[15:0], rs1[15:0]}.')
s('packh', 'packh rd, rs1, rs2', 'Pack low bytes: rd = zext({rs2[7:0], rs1[7:0]}).')
s('brev8', 'brev8 rd, rs1', 'Reverse the bits within each byte of rs1.')
s('zip', 'zip rd, rs1', 'Bit interleave: the low half of rs1 goes to the even bit positions and the high half to the odd bit positions of rd (RV32 only).')
s('unzip', 'unzip rd, rs1', 'Bit deinterleave (inverse of zip): even bits of rs1 go to the low half of rd, odd bits to the high half (RV32 only).')
s('xperm4', 'xperm4 rd, rs1, rs2', 'Nibble-wise lookup: each 4-bit element of rs2 selects a nibble of rs1 (0 if the index is out of range).')
s('xperm8', 'xperm8 rd, rs1, rs2', 'Byte-wise lookup: each byte of rs2 selects a byte of rs1 (0 if the index is out of range).')
# Zkne / Zknd / Zknh / Zksed / Zksh
s('aes32esi', 'aes32esi rd, rs1, rs2, bs', 'AES final-round encryption step (RV32): SubBytes on byte bs of rs2, rotated into place and XORed with rs1.')
s('aes32esmi', 'aes32esmi rd, rs1, rs2, bs', 'AES middle-round encryption step (RV32): SubBytes + partial MixColumns on byte bs of rs2, XORed with rs1.')
s('aes32dsi', 'aes32dsi rd, rs1, rs2, bs', 'AES final-round decryption step (RV32): inverse SubBytes on byte bs of rs2, rotated into place and XORed with rs1.')
s('aes32dsmi', 'aes32dsmi rd, rs1, rs2, bs', 'AES middle-round decryption step (RV32): inverse SubBytes + partial inverse MixColumns on byte bs of rs2, XORed with rs1.')
s('sha256sig0', 'sha256sig0 rd, rs1', 'SHA2-256 σ0: rd = ror(rs1, 7) ^ ror(rs1, 18) ^ (rs1 >> 3).')
s('sha256sig1', 'sha256sig1 rd, rs1', 'SHA2-256 σ1: rd = ror(rs1, 17) ^ ror(rs1, 19) ^ (rs1 >> 10).')
s('sha256sum0', 'sha256sum0 rd, rs1', 'SHA2-256 Σ0: rd = ror(rs1, 2) ^ ror(rs1, 13) ^ ror(rs1, 22).')
s('sha256sum1', 'sha256sum1 rd, rs1', 'SHA2-256 Σ1: rd = ror(rs1, 6) ^ ror(rs1, 11) ^ ror(rs1, 25).')
s('sha512sig0h', 'sha512sig0h rd, rs1, rs2', 'SHA2-512 σ0, high half (RV32): computes the upper 32 bits of σ0 from the 64-bit value {rs2, rs1}.')
s('sha512sig0l', 'sha512sig0l rd, rs1, rs2', 'SHA2-512 σ0, low half (RV32): computes the lower 32 bits of σ0 from the 64-bit value {rs2, rs1}.')
s('sha512sig1h', 'sha512sig1h rd, rs1, rs2', 'SHA2-512 σ1, high half (RV32).')
s('sha512sig1l', 'sha512sig1l rd, rs1, rs2', 'SHA2-512 σ1, low half (RV32).')
s('sha512sum0r', 'sha512sum0r rd, rs1, rs2', 'SHA2-512 Σ0, one 32-bit half (RV32); call twice with swapped operands for the full result.')
s('sha512sum1r', 'sha512sum1r rd, rs1, rs2', 'SHA2-512 Σ1, one 32-bit half (RV32); call twice with swapped operands for the full result.')
s('sm4ed', 'sm4ed rd, rs1, rs2, bs', 'SM4 encryption/decryption round step: S-box on byte bs of rs2, linear transform L, XORed with rs1.')
s('sm4ks', 'sm4ks rd, rs1, rs2, bs', "SM4 key-schedule step: S-box on byte bs of rs2, linear transform L', XORed with rs1.")
s('sm3p0', 'sm3p0 rd, rs1', 'SM3 P0 permutation: rd = rs1 ^ rol(rs1, 9) ^ rol(rs1, 17).')
s('sm3p1', 'sm3p1 rd, rs1', 'SM3 P1 permutation: rd = rs1 ^ rol(rs1, 15) ^ rol(rs1, 23).')
# Zfbfmin
s('fcvt.bf16.s', 'fcvt.bf16.s fd, fs1, rm', 'Convert single to BFloat16: fd = (bf16) fs1, rounded per rm (NaN-boxed in fd).')
s('fcvt.s.bf16', 'fcvt.s.bf16 fd, fs1, rm', 'Convert BFloat16 to single: fd = (float) fs1 (always exact).')

# ---------------- floating-point helpers (Q, Zfh, Zfa) ----------------
PREC = {'s': 'single', 'd': 'double', 'h': 'half', 'q': 'quad'}
WIDTH = {'h': 16, 's': 32, 'd': 64, 'q': 128}
FBASE = {   # base -> description template, {p} = precision word
    'fmadd': 'Fused multiply-add ({p}): fd = fs1 × fs2 + fs3 with a single rounding (rm).',
    'fmsub': 'Fused multiply-subtract ({p}): fd = fs1 × fs2 - fs3 with a single rounding.',
    'fnmsub': 'Negated fused multiply-subtract ({p}): fd = -(fs1 × fs2) + fs3 with a single rounding.',
    'fnmadd': 'Negated fused multiply-add ({p}): fd = -(fs1 × fs2) - fs3 with a single rounding.',
    'fadd': 'Add ({p}): fd = fs1 + fs2, rounded per rm.', 'fsub': 'Subtract ({p}): fd = fs1 - fs2, rounded per rm.',
    'fmul': 'Multiply ({p}): fd = fs1 × fs2, rounded per rm.', 'fdiv': 'Divide ({p}): fd = fs1 / fs2, rounded per rm.',
    'fsqrt': 'Square root ({p}): fd = sqrt(fs1), rounded per rm.',
    'fsgnj': 'Sign injection ({p}): fd = |fs1| with the sign of fs2.',
    'fsgnjn': 'Negated sign injection ({p}): fd = |fs1| with the inverted sign of fs2.',
    'fsgnjx': 'XOR sign injection ({p}): fd = fs1 with sign = sign(fs1) XOR sign(fs2).',
    'fmin': 'Minimum ({p}): fd = min(fs1, fs2); -0.0 < +0.0, and if only one input is NaN the other is returned.',
    'fmax': 'Maximum ({p}): fd = max(fs1, fs2); -0.0 < +0.0, and if only one input is NaN the other is returned.',
    'feq': 'Compare equal ({p}): rd = (fs1 == fs2) ? 1 : 0. Quiet comparison; any NaN gives 0.',
    'flt': 'Compare less than ({p}): rd = (fs1 < fs2) ? 1 : 0. Any NaN gives 0 and raises the invalid flag.',
    'fle': 'Compare less or equal ({p}): rd = (fs1 <= fs2) ? 1 : 0. Any NaN gives 0 and raises the invalid flag.',
    'fclass': 'Classify ({p}): rd = one-hot 10-bit mask: -inf, -normal, -subnormal, -0, +0, +subnormal, +normal, +inf, signaling NaN, quiet NaN.',
    'fli': 'Load FP constant ({p}): fd = one of 32 predefined constants selected by the rs1 field (e.g. -1.0, min normal, 0.5, 1.0, 2.0, inf, canonical NaN).',
    'fminm': 'Minimum ({p}) with NaN propagation: like fmin, but returns the canonical NaN if either input is NaN.',
    'fmaxm': 'Maximum ({p}) with NaN propagation: like fmax, but returns the canonical NaN if either input is NaN.',
    'fround': 'Round to integral value ({p}): fd = fs1 rounded to an integer per rm, kept in FP format; does not raise inexact.',
    'froundnx': 'Round to integral value ({p}): like fround, but raises the inexact flag if the value changed.',
    'fleq': 'Quiet less-or-equal ({p}): rd = (fs1 <= fs2) ? 1 : 0, without raising invalid for quiet NaN inputs.',
    'fltq': 'Quiet less-than ({p}): rd = (fs1 < fs2) ? 1 : 0, without raising invalid for quiet NaN inputs.',
}
INT_DEST = re.compile(r'^(fcvt\.wu?\.|fcvtmod\.|fmv\.x\.|fmvh\.x\.|feq|flt|fle|fclass)')
INT_SRC = re.compile(r'^(fcvt\.[hsdq]\.wu?$|fmv\.[hwsdq]\.x$|fmvp\.)')

def fp_meta(mn, toks):
    a = [t for t in toks if '=' not in t]
    if mn.startswith('fl') and 'imm12' in a and not mn.startswith('fli'):
        p = mn[-1]; return ('%s fd, offset(rs1)' % mn,
                            'Load %s-precision float: fd = M[rs1 + sext(offset)][%d:0].' % (PREC[p], WIDTH[p] - 1))
    if 'imm12hi' in a:
        p = mn[-1]; return ('%s fs2, offset(rs1)' % mn,
                            'Store %s-precision float: M[rs1 + sext(offset)] = fs2[%d:0].' % (PREC[p], WIDTH[p] - 1))
    d = 'rd' if INT_DEST.match(mn) else 'fd'
    src_int = bool(INT_SRC.match(mn))
    ops = [d]
    if mn.startswith('fli.'):
        ops.append('imm')
    else:
        if 'rs1' in a: ops.append('rs1' if src_int else 'fs1')
        if 'rs2' in a: ops.append('rs2' if src_int else 'fs2')
        if 'rs3' in a: ops.append('fs3')
    if 'rm' in a: ops.append('rm')
    asm = mn + ' ' + ', '.join(ops)
    m = re.fullmatch(r'fcvt\.([hsdq])\.([hsdq])', mn)
    if m:
        to, fr = m[1], m[2]
        exact = WIDTH[to] > WIDTH[fr]
        return asm, 'Convert %s to %s: fd = (%s) fs1%s.' % (PREC[fr], PREC[to], PREC[to],
                                                            ' (always exact)' if exact else ', rounded per rm')
    m = re.fullmatch(r'fcvt\.(wu?)\.([hsdq])', mn)
    if m:
        return asm, 'Convert %s to %s int32: rd = (%s) fs1, rounded per rm; out-of-range values saturate.' % (
            PREC[m[2]], 'unsigned' if m[1] == 'wu' else 'signed', 'uint32' if m[1] == 'wu' else 'int32')
    m = re.fullmatch(r'fcvt\.([hsdq])\.(wu?)', mn)
    if m:
        exact = WIDTH[m[1]] > 32
        return asm, 'Convert %s int32 to %s: fd = (%s) rs1%s.' % ('unsigned' if m[2] == 'wu' else 'signed', PREC[m[1]],
                                                                PREC[m[1]], ' (always exact)' if exact else ', rounded per rm')
    special = {
        'fmv.x.h': 'Move bit pattern from half-precision float to integer register: rd = sext(fs1[15:0]).',
        'fmv.h.x': 'Move bit pattern from integer to half-precision float register: fd = rs1[15:0] (NaN-boxed).',
        'fcvtmod.w.d': 'Convert double to int32 with modular wraparound (rounds toward zero, result mod 2^32), as required by JavaScript; rm field must be RTZ.',
        'fmvh.x.d': 'Move the upper half of a double to an integer register: rd = fs1[63:32] (RV32).',
        'fmvp.d.x': 'Build a double from two integer registers: fd = {rs2, rs1} (RV32).',
    }
    if mn in special:
        return asm, special[mn]
    base, p = mn.rsplit('.', 1)
    return asm, FBASE[base].format(p=PREC[p])

# --------------------------------------------------------------------------
# Vector: assembly syntax + description rules
# --------------------------------------------------------------------------
VFUNCT3 = {0: 'OPIVV', 1: 'OPFVV', 2: 'OPMVV', 3: 'OPIVI', 4: 'OPIVX', 5: 'OPFVF', 6: 'OPMVX', 7: 'OPCFG'}
MACC = {'vmacc', 'vnmsac', 'vmadd', 'vnmsub', 'vwmacc', 'vwmaccu', 'vwmaccsu', 'vwmaccus', 'vfmacc', 'vfnmacc',
        'vfmsac', 'vfnmsac', 'vfmadd', 'vfnmadd', 'vfmsub', 'vfnmsub', 'vfwmacc', 'vfwnmacc', 'vfwmsac', 'vfwnmsac',
        'vfwmaccbf16'}
VB = {  # base mnemonic -> operation description
 'vadd': 'Add', 'vsub': 'Subtract', 'vrsub': 'Reverse subtract: vd = scalar/imm - vs2', 'vand': 'Bitwise AND',
 'vor': 'Bitwise OR', 'vxor': 'Bitwise XOR', 'vsll': 'Shift left logical', 'vsrl': 'Shift right logical',
 'vsra': 'Shift right arithmetic', 'vminu': 'Unsigned minimum', 'vmin': 'Signed minimum', 'vmaxu': 'Unsigned maximum',
 'vmax': 'Signed maximum', 'vmul': 'Multiply, low SEW bits', 'vmulh': 'Multiply signed, high SEW bits',
 'vmulhu': 'Multiply unsigned, high SEW bits', 'vmulhsu': 'Multiply signed × unsigned, high SEW bits',
 'vdiv': 'Signed divide', 'vdivu': 'Unsigned divide', 'vrem': 'Signed remainder', 'vremu': 'Unsigned remainder',
 'vadc': 'Add with carry-in from mask v0', 'vsbc': 'Subtract with borrow-in from mask v0',
 'vmadc': 'Carry-out of add (optionally with carry-in from v0), written as a mask',
 'vmsbc': 'Borrow-out of subtract (optionally with borrow-in from v0), written as a mask',
 'vmseq': 'Compare equal, writes a mask', 'vmsne': 'Compare not equal, writes a mask',
 'vmsltu': 'Compare unsigned less than, writes a mask', 'vmslt': 'Compare signed less than, writes a mask',
 'vmsleu': 'Compare unsigned less or equal, writes a mask', 'vmsle': 'Compare signed less or equal, writes a mask',
 'vmsgtu': 'Compare unsigned greater than, writes a mask', 'vmsgt': 'Compare signed greater than, writes a mask',
 'vmerge': 'Merge: vd[i] = v0[i] ? op1[i] : vs2[i]', 'vsaddu': 'Saturating unsigned add', 'vsadd': 'Saturating signed add',
 'vssubu': 'Saturating unsigned subtract', 'vssub': 'Saturating signed subtract',
 'vaaddu': 'Averaging unsigned add (rounded per vxrm)', 'vaadd': 'Averaging signed add (rounded per vxrm)',
 'vasubu': 'Averaging unsigned subtract (rounded per vxrm)', 'vasub': 'Averaging signed subtract (rounded per vxrm)',
 'vsmul': 'Signed fractional multiply with rounding and saturation',
 'vssrl': 'Scaling shift right logical (rounded per vxrm)', 'vssra': 'Scaling shift right arithmetic (rounded per vxrm)',
 'vnsrl': 'Narrowing shift right logical: 2·SEW source, SEW result', 'vnsra': 'Narrowing shift right arithmetic: 2·SEW source, SEW result',
 'vnclipu': 'Narrowing unsigned fixed-point clip (rounded, saturated)', 'vnclip': 'Narrowing signed fixed-point clip (rounded, saturated)',
 'vwaddu': 'Widening unsigned add (2·SEW result)', 'vwadd': 'Widening signed add (2·SEW result)',
 'vwsubu': 'Widening unsigned subtract (2·SEW result)', 'vwsub': 'Widening signed subtract (2·SEW result)',
 'vwmulu': 'Widening unsigned multiply', 'vwmul': 'Widening signed multiply', 'vwmulsu': 'Widening signed × unsigned multiply',
 'vmacc': 'Multiply-add, overwrite addend: vd = (op1 × vs2) + vd', 'vnmsac': 'Multiply-subtract, overwrite minuend: vd = -(op1 × vs2) + vd',
 'vmadd': 'Multiply-add, overwrite multiplicand: vd = (op1 × vd) + vs2', 'vnmsub': 'Multiply-subtract, overwrite multiplicand: vd = -(op1 × vd) + vs2',
 'vwmaccu': 'Widening unsigned multiply-add: vd(2·SEW) += op1 × vs2', 'vwmacc': 'Widening signed multiply-add: vd(2·SEW) += op1 × vs2',
 'vwmaccsu': 'Widening signed(op1) × unsigned(vs2) multiply-add', 'vwmaccus': 'Widening unsigned(op1) × signed(vs2) multiply-add',
 'vredsum': 'Sum reduction: vd[0] = vs1[0] + Σ vs2[i]', 'vredand': 'AND reduction: vd[0] = vs1[0] & all vs2[i]',
 'vredor': 'OR reduction', 'vredxor': 'XOR reduction', 'vredminu': 'Unsigned minimum reduction', 'vredmin': 'Signed minimum reduction',
 'vredmaxu': 'Unsigned maximum reduction', 'vredmax': 'Signed maximum reduction',
 'vwredsumu': 'Widening unsigned sum reduction (2·SEW accumulator)', 'vwredsum': 'Widening signed sum reduction (2·SEW accumulator)',
 'vmand': 'Mask AND', 'vmnand': 'Mask NAND', 'vmandn': 'Mask AND-NOT: vd = vs2 & ~vs1', 'vmxor': 'Mask XOR', 'vmor': 'Mask OR',
 'vmnor': 'Mask NOR', 'vmorn': 'Mask OR-NOT: vd = vs2 | ~vs1', 'vmxnor': 'Mask XNOR',
 'vcpop': 'Count set mask bits: rd = number of active elements of vs2 with mask bit 1',
 'vfirst': 'Find first set mask bit: rd = index of the first active set bit in vs2, or -1',
 'vmsbf': 'Set-before-first mask bit', 'vmsif': 'Set-including-first mask bit', 'vmsof': 'Set-only-first mask bit',
 'viota': 'Iota: vd[i] = number of set mask bits in vs2 below element i', 'vid': 'Element index: vd[i] = i',
 'vmv': 'Move', 'vfmv': 'FP move', 'vslideup': 'Slide up: vd[i + offset] = vs2[i]', 'vslidedown': 'Slide down: vd[i] = vs2[i + offset]',
 'vslide1up': 'Slide up by one, inserting x[rs1] at element 0', 'vslide1down': 'Slide down by one, inserting x[rs1] at the top element',
 'vfslide1up': 'Slide up by one, inserting f[rs1] at element 0', 'vfslide1down': 'Slide down by one, inserting f[rs1] at the top element',
 'vrgather': 'Register gather: vd[i] = vs2[index[i]] (0 if index ≥ VLMAX)', 'vrgatherei16': 'Register gather with 16-bit indices from vs1',
 'vcompress': 'Compress: pack the elements of vs2 selected by mask vs1 contiguously into vd',
 'vmv1r': 'Whole-register move of 1 vector register', 'vmv2r': 'Whole-register move of 2 vector registers',
 'vmv4r': 'Whole-register move of 4 vector registers', 'vmv8r': 'Whole-register move of 8 vector registers',
 'vzext': 'Zero-extend each element from SEW/2, SEW/4 or SEW/8 (vf2/vf4/vf8)', 'vsext': 'Sign-extend each element from SEW/2, SEW/4 or SEW/8 (vf2/vf4/vf8)',
 'vfadd': 'FP add', 'vfsub': 'FP subtract', 'vfrsub': 'FP reverse subtract: vd = f[rs1] - vs2', 'vfmul': 'FP multiply',
 'vfdiv': 'FP divide', 'vfrdiv': 'FP reverse divide: vd = f[rs1] / vs2', 'vfmin': 'FP minimum', 'vfmax': 'FP maximum',
 'vfsgnj': 'FP sign injection', 'vfsgnjn': 'FP negated sign injection', 'vfsgnjx': 'FP XOR sign injection',
 'vfsqrt': 'FP square root', 'vfrsqrt7': 'FP reciprocal square-root estimate (7 bits)', 'vfrec7': 'FP reciprocal estimate (7 bits)',
 'vfclass': 'FP classify (10-bit class mask per element)', 'vfmerge': 'FP merge: vd[i] = v0[i] ? f[rs1] : vs2[i]',
 'vmfeq': 'FP compare equal, writes a mask', 'vmfne': 'FP compare not equal, writes a mask', 'vmflt': 'FP compare less than, writes a mask',
 'vmfle': 'FP compare less or equal, writes a mask', 'vmfgt': 'FP compare greater than, writes a mask', 'vmfge': 'FP compare greater or equal, writes a mask',
 'vfmacc': 'FP multiply-add: vd = +(op1 × vs2) + vd', 'vfnmacc': 'FP negated multiply-add: vd = -(op1 × vs2) - vd',
 'vfmsac': 'FP multiply-subtract: vd = +(op1 × vs2) - vd', 'vfnmsac': 'FP negated multiply-subtract: vd = -(op1 × vs2) + vd',
 'vfmadd': 'FP multiply-add, overwrite multiplicand: vd = +(op1 × vd) + vs2', 'vfnmadd': 'FP negated multiply-add: vd = -(op1 × vd) - vs2',
 'vfmsub': 'FP multiply-subtract, overwrite multiplicand: vd = +(op1 × vd) - vs2', 'vfnmsub': 'FP negated multiply-subtract: vd = -(op1 × vd) + vs2',
 'vfwadd': 'Widening FP add (2·SEW result)', 'vfwsub': 'Widening FP subtract (2·SEW result)', 'vfwmul': 'Widening FP multiply',
 'vfwmacc': 'Widening FP multiply-add', 'vfwnmacc': 'Widening FP negated multiply-add', 'vfwmsac': 'Widening FP multiply-subtract',
 'vfwnmsac': 'Widening FP negated multiply-subtract',
 'vfredusum': 'FP unordered sum reduction', 'vfredosum': 'FP ordered sum reduction', 'vfredmin': 'FP minimum reduction',
 'vfredmax': 'FP maximum reduction', 'vfwredusum': 'Widening FP unordered sum reduction', 'vfwredosum': 'Widening FP ordered sum reduction',
 # Zvbb / Zvkb / Zvbc / Zvkg / Zvkned / Zvknh / Zvksed / Zvksh / Zvfbf*
 'vandn': 'AND-NOT: vd = vs2 & ~op1', 'vbrev': 'Reverse all bits in each element', 'vbrev8': 'Reverse the bits within each byte',
 'vrev8': 'Reverse the bytes in each element', 'vclz': 'Count leading zeros per element', 'vctz': 'Count trailing zeros per element',
 'vrol': 'Rotate left', 'vror': 'Rotate right', 'vwsll': 'Widening shift left logical (2·SEW result)',
 'vclmul': 'Carry-less multiply, low SEW bits (SEW = 64)', 'vclmulh': 'Carry-less multiply, high SEW bits (SEW = 64)',
 'vghsh': 'GHASH add-multiply (GCM): vd = (vd ^ vs1) · vs2 in GF(2^128)', 'vgmul': 'GHASH multiply (GCM): vd = vd · vs2 in GF(2^128)',
 'vaesef': 'AES final-round encryption', 'vaesem': 'AES middle-round encryption', 'vaesdf': 'AES final-round decryption',
 'vaesdm': 'AES middle-round decryption', 'vaesz': 'AES round zero: vd = vd ^ round key (AddRoundKey)',
 'vaeskf1': 'AES-128 forward key-schedule round (round number in uimm)', 'vaeskf2': 'AES-256 forward key-schedule round (round number in uimm)',
 'vsha2ms': 'SHA-2 message schedule (4 words)', 'vsha2ch': 'SHA-2 two compression rounds, using the high message-schedule words',
 'vsha2cl': 'SHA-2 two compression rounds, using the low message-schedule words',
 'vsm4k': 'SM4 key expansion (4 round keys, round group in uimm)', 'vsm4r': 'SM4 four encryption rounds',
 'vsm3c': 'SM3 compression, two rounds (round number in uimm)', 'vsm3me': 'SM3 message expansion (8 words)',
 'vfncvtbf16': 'Narrowing convert FP32 → BFloat16', 'vfwcvtbf16': 'Widening convert BFloat16 → FP32 (exact)',
 'vfwmaccbf16': 'Widening BFloat16 multiply-add into FP32: vd(FP32) += op1 × vs2',
}
VFULL = {  # complete descriptions for mnemonics whose form suffix is not generic
 'vsetvli': 'Set vector length and type: AVL from rs1 (rs1 = x0: keep/maximise), vtype from the immediate; rd = new vl.',
 'vsetivli': 'Set vector length and type with an immediate AVL (uimm) and immediate vtype; rd = new vl.',
 'vsetvl': 'Set vector length and type from registers: AVL from rs1, vtype from rs2; rd = new vl.',
 'vmv.v.v': 'Copy vector: vd[i] = vs1[i].', 'vmv.v.x': 'Splat integer: vd[i] = x[rs1].', 'vmv.v.i': 'Splat immediate: vd[i] = simm5.',
 'vmv.x.s': 'Move element 0 to an integer register: rd = vs2[0] (sign-extended / truncated to XLEN).',
 'vmv.s.x': 'Move an integer register into element 0: vd[0] = x[rs1].',
 'vfmv.f.s': 'Move element 0 to an FP register: fd = vs2[0].', 'vfmv.s.f': 'Move an FP register into element 0: vd[0] = f[rs1].',
 'vfmv.v.f': 'Splat FP scalar: vd[i] = f[rs1].', 'vcpop.v': 'Population count per element (Zvbb).',
 'vfcvt.xu.f.v': 'Convert FP → unsigned integer (same width), rounded per frm.', 'vfcvt.x.f.v': 'Convert FP → signed integer (same width), rounded per frm.',
 'vfcvt.rtz.xu.f.v': 'Convert FP → unsigned integer (same width), rounding toward zero.', 'vfcvt.rtz.x.f.v': 'Convert FP → signed integer (same width), rounding toward zero.',
 'vfcvt.f.xu.v': 'Convert unsigned integer → FP (same width).', 'vfcvt.f.x.v': 'Convert signed integer → FP (same width).',
 'vfwcvt.xu.f.v': 'Widening convert FP → unsigned integer (2·SEW).', 'vfwcvt.x.f.v': 'Widening convert FP → signed integer (2·SEW).',
 'vfwcvt.rtz.xu.f.v': 'Widening convert FP → unsigned integer (2·SEW), rounding toward zero.', 'vfwcvt.rtz.x.f.v': 'Widening convert FP → signed integer (2·SEW), rounding toward zero.',
 'vfwcvt.f.xu.v': 'Widening convert unsigned integer → FP (2·SEW).', 'vfwcvt.f.x.v': 'Widening convert signed integer → FP (2·SEW).',
 'vfwcvt.f.f.v': 'Widening convert FP → FP (2·SEW, exact).',
 'vfncvt.xu.f.w': 'Narrowing convert FP (2·SEW) → unsigned integer (SEW).', 'vfncvt.x.f.w': 'Narrowing convert FP (2·SEW) → signed integer (SEW).',
 'vfncvt.rtz.xu.f.w': 'Narrowing convert FP (2·SEW) → unsigned integer (SEW), rounding toward zero.', 'vfncvt.rtz.x.f.w': 'Narrowing convert FP (2·SEW) → signed integer (SEW), rounding toward zero.',
 'vfncvt.f.xu.w': 'Narrowing convert unsigned integer (2·SEW) → FP (SEW).', 'vfncvt.f.x.w': 'Narrowing convert signed integer (2·SEW) → FP (SEW).',
 'vfncvt.f.f.w': 'Narrowing convert FP (2·SEW) → FP (SEW), rounded per frm.', 'vfncvt.rod.f.f.w': 'Narrowing convert FP (2·SEW) → FP (SEW), rounding to odd.',
}
FORM = {'vv': 'vector-vector: op1 = vs1', 'vx': 'vector-scalar: op1 = x[rs1]', 'vi': 'vector-immediate: op1 = imm',
        'vf': 'vector-scalar: op1 = f[rs1]', 'wv': 'wide vs2 (2·SEW) with vs1', 'wx': 'wide vs2 (2·SEW) with x[rs1]',
        'wi': 'wide vs2 (2·SEW) with an immediate', 'wf': 'wide vs2 (2·SEW) with f[rs1]',
        'vvm': 'vector-vector, using mask v0', 'vxm': 'vector-scalar x[rs1], using mask v0', 'vim': 'vector-immediate, using mask v0',
        'vfm': 'vector-scalar f[rs1], using mask v0', 'vs': 'vs1[0] / element group 0 of vs2 as scalar operand',
        'mm': 'mask-mask', 'm': 'mask source', 'v': 'unary', 'vm': 'mask vs1 selects elements',
        'vf2': 'from SEW/2', 'vf4': 'from SEW/4', 'vf8': 'from SEW/8'}

def v_mem(mn, a, store):
    reg = 'vs3' if store else 'vd'
    m = re.fullmatch(r'v([ls])(\d)re(\d+)\.v|v([ls])(\d)r\.v', mn)
    if m:
        n = m[2] or m[5]
        eew = (' (EEW = %s)' % m[3]) if m[3] else ''
        return ('%s %s, (rs1)' % (mn, reg),
                'Whole-register %s of %s vector register%s%s: ignores vl/vtype.' % ('store' if store else 'load', n, '' if n == '1' else 's', eew))
    if mn in ('vlm.v', 'vsm.v'):
        return ('%s %s, (rs1)' % (mn, reg), 'Mask %s: transfers ceil(vl/8) bytes between memory at rs1 and %s.' % ('store' if store else 'load', reg))
    m = re.fullmatch(r'v[ls]e(\d+)(ff)?\.v', mn)
    if m:
        return ('%s %s, (rs1), vm' % (mn, reg),
                'Unit-stride %s, EEW = %s%s. nf > 0 selects the segment form v%sseg<nf+1>e%s.v.' % (
                    'store' if store else 'load', m[1], ', fault-only-first (faults after element 0 shrink vl instead of trapping)' if m[2] else '',
                    's' if store else 'l', m[1]))
    m = re.fullmatch(r'v[ls]se(\d+)\.v', mn)
    if m:
        return ('%s %s, (rs1), rs2, vm' % (mn, reg),
                'Strided %s, EEW = %s: element i at rs1 + i × rs2. nf > 0 selects the segment form.' % ('store' if store else 'load', m[1]))
    m = re.fullmatch(r'v[ls]([uo])xei(\d+)\.v', mn)
    if m:
        return ('%s %s, (rs1), vs2, vm' % (mn, reg),
                '%s indexed %s: element i at rs1 + vs2[i] (index EEW = %s). nf > 0 selects the segment form.' % (
                    'Ordered' if m[1] == 'o' else 'Unordered', 'store' if store else 'load', m[2]))
    raise SystemExit('unknown vector memory op ' + mn)

def v_meta(mn, toks, fields):
    a = [t for t in toks if '=' not in t]
    op = opcode_of(fields)
    if op in (0x07, 0x27):
        return v_mem(mn, a, op == 0x27)
    f3 = fval(fields, 14, 12)
    if mn.startswith('vset'):
        asm = {'vsetvli': 'vsetvli rd, rs1, vtypei', 'vsetivli': 'vsetivli rd, uimm, vtypei', 'vsetvl': 'vsetvl rd, rs1, rs2'}[mn]
        return asm, VFULL[mn]
    base, _, form = mn.partition('.')
    dest = {'vmv.x.s': 'rd', 'vcpop.m': 'rd', 'vfirst.m': 'rd', 'vfmv.f.s': 'fd'}.get(mn, 'vd')
    scal = None
    if 'vs1' in a: scal = 'vs1'
    elif 'rs1' in a: scal = 'fs1' if f3 == 5 else 'rs1'
    elif 'simm5' in a: scal = 'imm'
    elif 'zimm5' in a or 'zimm6lo' in a: scal = 'uimm'
    srcs = []
    if base in MACC:
        srcs = [scal, 'vs2']
    else:
        if 'vs2' in a: srcs.append('vs2')
        if scal: srcs.append(scal)
    ops = [dest] + [x for x in srcs if x]
    if 'vm' in a:
        ops.append('vm')
    elif form in ('vvm', 'vxm', 'vim', 'vfm'):
        ops.append('v0')
    asm = mn + ' ' + ', '.join(ops)
    if mn in VFULL:
        d = VFULL[mn]
    else:
        if base not in VB:
            raise SystemExit('no vector description for ' + mn)
        d = VB[base]
        if form in FORM:
            d += ' (' + FORM[form] + ')'
        d += '.'
    if 'vm' in a:
        d += ' Masked (vm = 0: only elements with v0.mask = 1) when written with v0.t.'
    return asm, d

def v_caps(fields, op):
    caps = {}
    if op in (0x07, 0x27):
        caps.update({'31..29': 'nf', '28': 'mew', '27..26': 'mop', '24..20': 'lumop' if op == 0x07 else 'sumop', '14..12': 'width', '25': 'vm'})
    else:
        caps.update({'31..26': 'funct6', '19..15': 'vs1', '24..20': 'vs2', '14..12': 'funct3', '25': 'vm'})
    return caps

def v_fmt(fields, op, mn):
    if op == 0x07:
        return 'VL'
    if op == 0x27:
        return 'VS'
    return VFUNCT3.get(fval(fields, 14, 12), 'V')

# --------------------------------------------------------------------------
# Emitters
# --------------------------------------------------------------------------
def emit_scalar(srcfile, names=None, show=None, rename=None, caps=None, fmt=None):
    data = read_ext(srcfile)
    for mn in (names or [k for k in data if not k.startswith('$')]):
        toks = data[mn] if mn in data else data['$' + mn]
        rn = dict(rename or {})
        if mn.startswith('fli.'):
            rn['rs1'] = [(19, 15, 'imm')]
        fields = to_fields(toks, rn)
        if mn in S:
            asm, d = S[mn]
        else:
            asm, d = fp_meta(mn, toks)
        f = fmt or fmt_of(fields, toks)
        emit(mn, f, asm, fields, caps, d, show=(show or {}).get(mn))

def emit_vector(srcfile, names=None):
    data = read_ext(srcfile)
    for mn in (names or [k for k in data if not k.startswith('$')]):
        toks = data[mn]
        fields = to_fields(toks, merge={(6, 0), (31, 26)})
        op = opcode_of(fields)
        if op in (0x07, 0x27):
            fields = to_fields(toks, merge={(6, 0)})
            out = []
            for f in fields:
                if f['hi'] == 31 and f['lo'] == 28 and 'v' in f:
                    out += [{'hi': 31, 'lo': 29, 'v': f['v'] >> 1}, {'hi': 28, 'lo': 28, 'v': f['v'] & 1}]
                else:
                    out.append(f)
            fields = out
        asm, d = v_meta(mn, toks, fields)
        emit(mn, v_fmt(fields, op, mn), asm, fields, v_caps(fields, op), d)

# ---- Zi* / Za* ----
group('Zihintntl', 'Zihintntl – Non-Temporal Locality Hints', 'Ch. 7 – HINT encodings of ADD / C.ADD with rd = x0 and rs2 = x2..x5')
emit_scalar('rv_zihintntl', ['ntl.p1', 'ntl.pall', 'ntl.s1', 'ntl.all'], fmt='R')
emit_scalar('rv_c_zihintntl', ['c.ntl.p1', 'c.ntl.pall', 'c.ntl.s1', 'c.ntl.all'], fmt='CR')

group('Zimop', 'Zimop – May-Be-Operations', 'Ch. 9 – n is split across bits 30, 27:26 and 21:20 (mop.r) or 30 and 27:26 (mop.rr)')
emit_scalar('rv_zimop', ['mop.r.N', 'mop.rr.N'], fmt='I')

group('Zicbom', 'Zicbom – Cache-Block Management', 'Ch. 19 (CMO)')
emit_scalar('rv_zicbo', ['cbo.clean', 'cbo.flush', 'cbo.inval'], fmt='I')
group('Zicboz', 'Zicboz – Cache-Block Zero', 'Ch. 19 (CMO)')
emit_scalar('rv_zicbo', ['cbo.zero'], fmt='I')
group('Zicbop', 'Zicbop – Cache-Block Prefetch Hints', 'Ch. 19 (CMO) – ORI-encoded HINTs with rd = x0; offset = imm[11:5] × 32')
emit_scalar('rv_zicbo', ['prefetch.i', 'prefetch.r', 'prefetch.w'], fmt='S',
            rename={'imm12hi': [(31, 25, 'offset[11:5]')]})

group('Zicfilp', 'Zicfilp – Landing Pads (CFI)', 'Ch. 33 – lpad is AUIPC with rd = x0')
emit_scalar('rv_zicfilp', ['lpad'], fmt='U', rename={'imm20': [(31, 12, 'LPL')]})
group('Zicfiss', 'Zicfiss – Shadow Stack (CFI)', 'Ch. 33 – encoded in the Zimop/Zcmop space; RV32 subset (ssamoswap.d is RV64-only)')
emit_scalar('rv_zicfiss', ['sspush.x1', 'sspush.x5', 'sspopchk.x1', 'sspopchk.x5', 'ssrdp', 'ssamoswap.w'], fmt='R')
emit_scalar('rv_c_zicfiss', ['c.sspush.x1', 'c.sspopchk.x5'], fmt='CI')

group('Zilsd', 'Zilsd – Load/Store Pair (RV32)', 'Ch. 34 – rd/rs2 name an even/odd register pair; reuses the RV64 LD/SD encodings')

group('Zawrs', 'Zawrs – Wait-on-Reservation-Set', 'Ch. 13')
emit_scalar('rv_zawrs', fmt='I')
group('Zacas', 'Zacas – Atomic Compare-and-Swap', 'Ch. 14 – RV32 subset (amocas.q is RV64-only)')
emit_scalar('rv_zacas', fmt='R')
group('Zabha', 'Zabha – Byte and Halfword Atomics', 'Ch. 15 – amocas.b/.h additionally require Zacas')
emit_scalar('rv_zabha', fmt='R')
emit_scalar('rv_zabha_zacas', fmt='R')
group('Zalasr', 'Zalasr – Load-Acquire / Store-Release', 'Ch. 16 – RV32 subset (ld.aq / sd.rl are RV64-only)')
emit_scalar('rv_zalasr', ['lb.aq', 'lh.aq', 'lw.aq', 'sb.rl', 'sh.rl', 'sw.rl'], fmt='R')

# ---- floating point ----
group('Q', '"Q" Quad-Precision Floating-Point', 'Ch. 22 – requires D; on RV32 there is no fmv.x.q / fmv.q.x')
emit_scalar('rv_q', fmt=None)
group('Zfhmin', 'Zfhmin – Minimal Half-Precision', 'Ch. 23 – loads/stores, moves and conversions only')
emit_scalar('rv_zfhmin')
emit_scalar('rv_d_zfhmin')
emit_scalar('rv_q_zfhmin')
group('Zfh', 'Zfh – Half-Precision Arithmetic', 'Ch. 23 – Zfh = Zfhmin + these instructions')
emit_scalar('rv_zfh')
group('Zfbfmin', 'Zfbfmin – Scalar BFloat16 Conversions', 'Ch. 24 – also requires Zfhmin-style flh/fsh/fmv.x.h/fmv.h.x')
emit_scalar('rv_zfbfmin')
group('Zfa', 'Zfa – Additional Floating-Point Instructions', 'Ch. 25 – .h requires Zfh, .d requires D, .q requires Q')
emit_scalar('rv_f_zfa')
emit_scalar('rv_d_zfa')
emit_scalar('rv32_d_zfa')
emit_scalar('rv_q_zfa')
emit_scalar('rv_zfh_zfa')

# ---- compressed ----
group('Zcb', 'Zcb – Simple Code-Size Saving Instructions', 'Ch. 28 (Zc*) – uses the reserved Q0 funct3=100 space and Q1 MISC-ALU')
emit_scalar('rv_zcb', fmt='C')
group('Zcmp', 'Zcmp – Push/Pop and Register Moves', 'Ch. 28 (Zc*) – reuses the c.fsdsp encoding space (incompatible with Zcd)')
emit_scalar('rv_zcmp', fmt='C')
group('Zcmt', 'Zcmt – Table Jump', 'Ch. 28 (Zc*) – cm.jt (index < 32) and cm.jalt (index ≥ 32) share one encoding; reuses c.fsdsp space')
data_zcmt = read_ext('rv_zcmt')
fz = to_fields(data_zcmt['cm.jalt'])
emit('cm.jt', 'C', S['cm.jt'][0], fz, None, S['cm.jt'][1])
emit('cm.jalt', 'C', S['cm.jalt'][0], fz, None, S['cm.jalt'][1])
group('Zcmop', 'Zcmop – Compressed May-Be-Operations', 'Ch. 28 (Zc*) – c.mop.n with n = 1, 3, …, 15 (bits 10:8 = n[3:1])')
emit_scalar('rv_zcmop', ['c.mop.N'], fmt='CI')

# ---- scalar crypto ----
group('Zbkb', 'Zbkb – Bit-Manipulation for Cryptography', 'Ch. 30 – includes rol, ror, rori, andn, orn, xnor and rev8 from Zbb')
group('Zbkc', 'Zbkc – Carry-less Multiply for Cryptography', 'Ch. 30 – the clmul / clmulh subset of Zbc')
group('Zbkx', 'Zbkx – Crossbar Permutations', 'Ch. 30')
emit_scalar('rv_zbkx', fmt='R')
group('Zknd', 'Zknd – NIST AES Decryption (RV32)', 'Ch. 30 – bs selects the byte of rs2')
emit_scalar('rv32_zknd', fmt='R', caps={'29..25': 'funct5'})
group('Zkne', 'Zkne – NIST AES Encryption (RV32)', 'Ch. 30 – bs selects the byte of rs2')
emit_scalar('rv32_zkne', fmt='R', caps={'29..25': 'funct5'})
group('Zknh', 'Zknh – NIST SHA-2 Hash (RV32)', 'Ch. 30')
emit_scalar('rv_zknh', fmt='I', caps={'29..25': 'funct5', '31..30': ''})
emit_scalar('rv32_zknh', fmt='R', caps={'29..25': 'funct5', '31..30': ''})
group('Zksed', 'Zksed – ShangMi SM4 Block Cipher', 'Ch. 30 – bs selects the byte of rs2')
emit_scalar('rv_zksed', fmt='R', caps={'29..25': 'funct5'})
group('Zksh', 'Zksh – ShangMi SM3 Hash', 'Ch. 30')
emit_scalar('rv_zksh', fmt='I', caps={'29..25': 'funct5'})

# ---- vector ----
group('V', '"V" Vector Extension', 'Ch. 31 – vm = 0 means masked by v0.t; nf > 0 on loads/stores selects the segment variants')
emit_vector('rv_v')
group('Zvfbfmin', 'Zvfbfmin – Vector BFloat16 Conversions', 'Ch. 24')
emit_vector('rv_zvfbfmin')
group('Zvfbfwma', 'Zvfbfwma – Vector BFloat16 Widening Multiply-Add', 'Ch. 24')
emit_vector('rv_zvfbfwma')
ZVKB = ['vandn.vv', 'vandn.vx', 'vbrev8.v', 'vrev8.v', 'vrol.vv', 'vrol.vx', 'vror.vv', 'vror.vx', 'vror.vi']
group('Zvkb', 'Zvkb – Vector Crypto Bit-Manipulation', 'Ch. 32 – subset of Zvbb')
emit_vector('rv_zvbb', ZVKB)
group('Zvbb', 'Zvbb – Vector Basic Bit-Manipulation', 'Ch. 32 – Zvbb = Zvkb + these instructions')
emit_vector('rv_zvbb', [k for k in read_ext('rv_zvbb') if k not in ZVKB and not k.startswith('$')])
group('Zvbc', 'Zvbc – Vector Carry-less Multiplication', 'Ch. 32 – SEW = 64 only')
emit_vector('rv_zvbc')
group('Zvkg', 'Zvkg – Vector GCM/GMAC', 'Ch. 32 – element groups of 4 × 32 bits')
emit_vector('rv_zvkg')
group('Zvkned', 'Zvkned – Vector AES Block Cipher', 'Ch. 32 – .vv: per element group; .vs: round key from element group 0 of vs2')
emit_vector('rv_zvkned')
group('Zvknh', 'Zvknha / Zvknhb – Vector SHA-2', 'Ch. 32 – Zvknha: SHA-256 (SEW = 32); Zvknhb: SHA-256 and SHA-512 (SEW = 32/64)')
emit_vector('rv_zvknha')
group('Zvksed', 'Zvksed – Vector SM4 Block Cipher', 'Ch. 32')
emit_vector('rv_zvksed')
group('Zvksh', 'Zvksh – Vector SM3 Hash', 'Ch. 32')
emit_vector('rv_zvksh')

text = '\n'.join(lines)

# --------------------------------------------------------------------------
# Hand-placed blocks: Zilsd/Zclsd (pseudo-ops with even-register fields) and
# the Zbkb/Zbkc groups (which reuse Zbb/Zbc encodings)
# --------------------------------------------------------------------------
zilsd = []
d = read_ext('rv32_zilsd')
# riscv-opcodes keeps only the last pseudo with the same name; rebuild both explicitly
zilsd.append('%-14s|I|%s|%s' % ('ld', S['ld'][0], '31..20:imm[11:0] 19..15:rs1 14..12=0x3 11..7:rd(even) 6..0=0x03'))
zilsd.append('%-14s|S|%s|%s' % ('sd', S['sd'][0], '31..25:imm[11:5] 24..20:rs2(even) 19..15:rs1 14..12=0x3 11..7:imm[4:0] 6..0=0x23'))
descs['ld'] = S['ld'][1]; descs['sd'] = S['sd'][1]
text = text.replace("# Zilsd | Zilsd – Load/Store Pair (RV32) | Ch. 34 – rd/rs2 name an even/odd register pair; reuses the RV64 LD/SD encodings",
                    "# Zilsd | Zilsd – Load/Store Pair (RV32) | Ch. 34 – rd/rs2 name an even/odd register pair; reuses the RV64 LD/SD encodings\n" + '\n'.join(zilsd))
zclsd = [
    '%-14s|CL|%s|%s' % ('c.ld', S['c.ld'][0], "15..13=0x3 12..10:uimm[5:3] 9..7:rs1' 6..5:uimm[7:6] 4..2:rd'(even) 1..0=0x0"),
    '%-14s|CS|%s|%s' % ('c.sd', S['c.sd'][0], "15..13=0x7 12..10:uimm[5:3] 9..7:rs1' 6..5:uimm[7:6] 4..2:rs2'(even) 1..0=0x0"),
    '%-14s|CI|%s|%s' % ('c.ldsp', S['c.ldsp'][0], '15..13=0x3 12:uimm[5] 11..7:rd(even) 6..2:uimm[4:3|8:6] 1..0=0x2'),
    '%-14s|CSS|%s|%s' % ('c.sdsp', S['c.sdsp'][0], '15..13=0x7 12..7:uimm[5:3|8:6] 6..2:rs2(even) 1..0=0x2'),
]
for k in ('c.ld', 'c.sd', 'c.ldsp', 'c.sdsp'):
    descs[k] = S[k][1]
text = text.replace("# Zcmop |", "# Zclsd | Zclsd – Compressed Load/Store Pair (RV32) | Ch. 34 – reuses the c.flw/c.fsw/c.flwsp/c.fswsp encodings (incompatible with Zcf)\n"
                    + '\n'.join(zclsd) + "\n\n# Zcmop |")

# Zbkb: own instructions + the Zbb instructions it includes (same encodings as on the Zbb rows)
zbkb = []
for mn in ('pack', 'packh', 'brev8'):
    fl = to_fields(read_ext('rv_zbkb')[mn])
    zbkb.append('%-14s|%s|%s|%s' % (mn, 'I' if mn == 'brev8' else 'R', S[mn][0], spec(fl)))
    descs[mn] = S[mn][1]
for mn in ('zip', 'unzip'):
    fl = to_fields(read_ext('rv32_zbkb')[mn])
    zbkb.append('%-14s|I|%s|%s' % (mn, S[mn][0], spec(fl)))
    descs[mn] = S[mn][1]
text = text.replace("# Zbkb | Zbkb – Bit-Manipulation for Cryptography | Ch. 30 – includes rol, ror, rori, andn, orn, xnor and rev8 from Zbb",
                    "# Zbkb | Zbkb – Bit-Manipulation for Cryptography | Ch. 30 – includes rol, ror, rori, andn, orn, xnor and rev8 from Zbb\n" + '\n'.join(zbkb)
                    + "\n@copy Zbb rol ror rori andn orn xnor rev8")
text = text.replace("# Zbkc | Zbkc – Carry-less Multiply for Cryptography | Ch. 30 – the clmul / clmulh subset of Zbc",
                    "# Zbkc | Zbkc – Carry-less Multiply for Cryptography | Ch. 30 – the clmul / clmulh subset of Zbc\n@copy Zbc clmul clmulh")

open(os.path.join(OUT, 'new_isa.txt'), 'w').write(text.strip() + '\n')
open(os.path.join(OUT, 'new_desc.txt'), 'w').write(''.join('%s|%s\n' % kv for kv in descs.items()))
n = sum(1 for l in text.splitlines() if l.strip() and not l.startswith('#') and not l.startswith('@'))
print('instructions', n, 'descriptions', len(descs))
