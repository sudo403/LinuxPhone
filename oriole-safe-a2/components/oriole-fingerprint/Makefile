PREFIX ?= /usr
DESTDIR ?=
LIBDIR ?= $(PREFIX)/lib
SYSCONFDIR ?= /etc
UNITDIR = $(DESTDIR)$(LIBDIR)/systemd/system
USERUNITDIR = $(DESTDIR)$(LIBDIR)/systemd/user
APPDIR = $(DESTDIR)$(LIBDIR)/oriole-fingerprint
PROGRAMS = oriole-fingerprint oriole-fingerprint-icon fp-env fp-storage
MODULES = unlock.py haptics.py storage.py logdw.py
PYTHON_FILES = $(addprefix src/,$(MODULES) oriole-fingerprint oriole-fingerprint-icon) tests/test_storage.py
SH_FILES = src/fp-env src/fp-storage tools/build-env.sh
CC ?= cc

.PHONY: install check

# The private Android root (/usr/lib/oriole-fingerprint/root) and the SELinux stub
# (/usr/lib/oriole-fingerprint/dummy.pol) are NOT installed here; see README.md.
install:
	@echo "Blocked: hardware security policy not qualified" >&2
	@exit 77

check:
	for f in $(SH_FILES); do sh -n $$f || exit 1; done
	python3 -B -c 'import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]' $(PYTHON_FILES)
	$(CC) -fsyntax-only -Wall -D_GNU_SOURCE tools/fp-bridge.c
	$(CC) -fsyntax-only -Wall -D_GNU_SOURCE tools/libfpprop.c
	PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
