# SPDX-License-Identifier: GPL-3.0-or-later
APP := Deck/PortalLab
SRC := $(APP)/source
PYTHON ?= python3
USB_CC ?= $(CC)

.PHONY: test ui-test usb
test:
	mkdir -p build
	$(CC) -std=c11 -Wall -Wextra -I$(SRC) tests/query_flags.c $(SRC)/portal.c -o build/query-test
	./build/query-test
	$(PYTHON) -B tests/bridge_test.py
	$(PYTHON) -B tests/save_failure.py

ui-test:
	mkdir -p build
	SDL_VIDEODRIVER=dummy $(PYTHON) -B tests/ui_test.py

usb:
	mkdir -p $(APP)/bin
	$(USB_CC) -O2 -Wall -Wextra -pthread -static -fno-ident -s $(SRC)/portal.c $(SRC)/usb.c -o $(APP)/bin/portal-usb
	chmod 755 $(APP)/bin/portal-usb
	cd $(APP) && $(PYTHON) -c 'from pathlib import Path; import hashlib; p = Path("bin/portal-usb"); Path("USB.sha256").write_text(hashlib.sha256(p.read_bytes()).hexdigest() + "  bin/portal-usb\n")'
