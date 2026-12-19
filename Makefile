PREFIX ?= /usr/local
LIBDIR = $(PREFIX)/lib/atk-battery
SYSTEMD_DIR ?= /etc/systemd/system

.PHONY: install uninstall
install:
	install -d $(DESTDIR)$(LIBDIR) $(DESTDIR)$(SYSTEMD_DIR)
	install -m 644 atk_battery.py bitmouse.py bitmouse_devices.py uhid_battery.py $(DESTDIR)$(LIBDIR)/
	sed 's|/usr/local/lib/atk-battery|$(LIBDIR)|' atk-battery.service > $(DESTDIR)$(SYSTEMD_DIR)/atk-battery.service
	chmod 644 $(DESTDIR)$(SYSTEMD_DIR)/atk-battery.service

uninstall:
	rm -f $(DESTDIR)$(SYSTEMD_DIR)/atk-battery.service
	rm -f $(DESTDIR)$(LIBDIR)/atk_battery.py $(DESTDIR)$(LIBDIR)/bitmouse.py $(DESTDIR)$(LIBDIR)/bitmouse_devices.py $(DESTDIR)$(LIBDIR)/uhid_battery.py $(DESTDIR)$(LIBDIR)/LICENSE.uhid-battery
	rmdir --ignore-fail-on-non-empty $(DESTDIR)$(LIBDIR)
