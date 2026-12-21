# RV32 Instruction Browser

A single-page reference of the RV32 instruction set (`index.html`): every instruction of the
unprivileged extensions (plus the common privileged ones) with its assembly syntax, a short
description and its instruction word broken down into bit fields. Extensions are grouped by
meta-extension (G, B, C, Zce, Zkn, …) and can be shown/hidden; an opcode view groups the
visible instructions by opcode (optionally + funct3/funct7).

Open `index.html` in a browser — it has no dependencies.

## Layout

| Path | Content |
|---|---|
| `index.html` | the generated page (committed, so it can be served directly, e.g. via GitHub Pages) |
| `src/template.html` | page template: styles, sidebar tree (`TREE`), rendering logic |
| `data/base_isa.txt` | hand-written, manually verified data: RV32I, Zifencei, Zicsr, Zihintpause, M, A, F, D, Zicond, Zba/Zbb/Zbc/Zbs, C, privileged |
| `data/base_desc.txt` | descriptions for the base data |
| `tools/gen.py` | generates the remaining extensions from [riscv-opcodes](https://github.com/riscv/riscv-opcodes): encodings from the repo, syntax and descriptions from rules / hand-written tables in the script |
| `tools/build.py` | assembles `index.html` (the data format is documented at the top of this file) |
| `tools/verify.py` | cross-checks all encodings against the ISA manual PDFs |

## Rebuild

```sh
make            # fetches riscv-opcodes at the pinned revision into build/, regenerates index.html
make verify UNPRIV_PDF=riscv-unprivileged.pdf PRIV_PDF=riscv-privileged.pdf   # needs pdftotext
```

Instructions whose encodings only appear as images in the manuals cannot be checked
textually; `verify.py` lists them.
