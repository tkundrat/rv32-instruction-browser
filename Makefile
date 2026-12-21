# Regenerate index.html from the template, the hand-verified base data and the
# instructions generated from riscv/riscv-opcodes (pinned to the revision below).
RISCV_OPCODES_URL ?= https://github.com/riscv/riscv-opcodes.git
RISCV_OPCODES_REV ?= f24ac23ec9fa947011781a09cd6fd25a7c36dc45
BUILD             ?= build
PYTHON            ?= python3
# PDFs of the RISC-V ISA manuals, needed only for `make verify`
UNPRIV_PDF        ?=
PRIV_PDF          ?=

all: index.html

$(BUILD)/riscv-opcodes:
	mkdir -p $(BUILD)
	git init -q $@
	git -C $@ fetch -q --depth 1 $(RISCV_OPCODES_URL) $(RISCV_OPCODES_REV)
	git -C $@ checkout -q FETCH_HEAD

$(BUILD)/new_isa.txt: tools/gen.py | $(BUILD)/riscv-opcodes
	$(PYTHON) tools/gen.py $(BUILD)/riscv-opcodes/extensions $(BUILD)

index.html: src/template.html data/base_isa.txt data/base_desc.txt $(BUILD)/new_isa.txt tools/build.py
	$(PYTHON) tools/build.py src/template.html data/base_isa.txt data/base_desc.txt \
	  $(BUILD)/new_isa.txt $(BUILD)/new_desc.txt $@

verify: index.html
	@test -n "$(UNPRIV_PDF)" || { echo "usage: make verify UNPRIV_PDF=riscv-unprivileged.pdf [PRIV_PDF=riscv-privileged.pdf]"; exit 2; }
	$(PYTHON) tools/verify.py index.html --unpriv "$(UNPRIV_PDF)" $(if $(PRIV_PDF),--priv "$(PRIV_PDF)")

clean:
	rm -rf $(BUILD)

.PHONY: all verify clean
