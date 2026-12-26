/* Single-use migration of a sealed fixture clone only. No overlay whiteouts
 * or OS files from A are applied over B. Reinstall the pinned APK in B. */
CHECK03(rename("/upper/data", "/upper/prior"));
CHECK03(mkdir("/upper/data",0755));
CHECK03(rename("/upper/prior/home", "/upper/data/home"));
CHECK03(mkdir("/upper/data/etc",0755));
CHECK03(mkdir("/upper/data/etc/systemd",0755));
CHECK03(mkdir("/upper/data/etc/systemd/system",0755));
CHECK03(mkdir("/upper/data/etc/systemd/system/nura-persistent-fixture.service.d",0755));
CHECK03(rename("/upper/prior/etc/systemd/system/nura-persistent-fixture.service.d/80-test.conf",
               "/upper/data/etc/systemd/system/nura-persistent-fixture.service.d/80-test.conf"));
CHECK03(mkdir("/upper/data/var",0755));
CHECK03(mkdir("/upper/data/var/lib",0755));
CHECK03(rename("/upper/prior/var/lib/nura-persistent-fixture",
               "/upper/data/var/lib/nura-persistent-fixture"));
