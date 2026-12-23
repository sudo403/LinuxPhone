# oriole-system - system services for the Pixel 6 (google-oriole)
PREFIX     ?= /usr
SYSCONFDIR ?= /etc
LIBDIR     ?= $(PREFIX)/lib
PROGDIR     = $(LIBDIR)/oriole-system
UNITDIR     = $(LIBDIR)/systemd/system

I755 = install -Dm755
I644 = install -Dm644

.PHONY: all install check check-container

all:
	@echo "nothing to build; use 'make install DESTDIR=...' or 'make check'"

install:
	test -n "$(DESTDIR)"
	$(I644) config/10-oriole-keep-names.link $(DESTDIR)$(LIBDIR)/systemd/network/10-oriole-keep-names.link
	$(I644) config/oriole-video.js $(DESTDIR)$(LIBDIR)/firefox/defaults/pref/oriole-video.js
	$(I755) src/oriole-wifi-recovery $(DESTDIR)$(PROGDIR)/oriole-wifi-recovery
	$(I644) systemd/oriole-wifi-recovery.service $(DESTDIR)$(UNITDIR)/oriole-wifi-recovery.service
	$(I755) src/oriole-time $(DESTDIR)$(PROGDIR)/oriole-time
	$(I644) systemd/oriole-time.service $(DESTDIR)$(UNITDIR)/oriole-time.service
	$(I644) systemd/oriole-time.timer $(DESTDIR)$(UNITDIR)/oriole-time.timer

check:
	for f in src/oriole-sleep-hook src/oriole-haptics-calibration src/oriole-charging-mode-generator src/oriole-time; do sh -n $$f || exit 1; done
	python3 tests/test_oriole_suspend.py
	python3 tests/test_wifi_recovery.py
	python3 tests/test_boot_log.py
