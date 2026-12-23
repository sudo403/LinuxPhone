PREFIX ?= /usr
DESTDIR ?=
LIBDIR ?= $(PREFIX)/lib
SYSCONFDIR ?= /etc
UNITDIR = $(DESTDIR)$(LIBDIR)/systemd/system
APPDIR = $(DESTDIR)$(LIBDIR)/gnss-oriole
NDK_CC ?= aarch64-linux-android30-clang

.PHONY: install check bridge

install:
	@echo "Blocked: hardware security policy not qualified" >&2
	@exit 77

check:
	sh -n src/gnss-oriole-start
	sh -n src/gnss-oriole-chain
	sh -n src/gnss-oriole-lto
	python3 -m py_compile src/logdw_receiver.py
	python3 -m unittest discover -s tests -v

# Helpers for the private Android root (needs the Android NDK); outputs land in build/
bridge:
	mkdir -p build
	$(NDK_CC) -O2 -Wall -o build/gnss-bridge tools/gnss-bridge/gnss-bridge.c
	$(NDK_CC) -O2 -Wall -o build/fake-sensorservice tools/gnss-bridge/fake-sensorservice.c
	$(NDK_CC) -O2 -Wall -o build/preload-exec tools/gnss-bridge/preload-exec.c
	$(NDK_CC) -O2 -Wall -shared -fPIC -o build/libgnss-shim.so tools/gnss-bridge/gnss-shim.c
