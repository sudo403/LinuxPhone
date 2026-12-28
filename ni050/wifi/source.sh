#!/bin/bash
set -euo pipefail
d=${NURA_DHD_SRC:-"$1/work/ni052/wifi52/dhd"}
rev=23fc2ef99f47e7a4c0f62a7c404f9fe718f2853b
test "$(git -C "$d" rev-parse HEAD)" = "$rev"
mkdir "$2"
git -C "$d" archive "$rev" | tar -xf - -C "$2"
# The Google modular profile masks even ENODEV as success. In this isolated
# diagnostic build propagate the real errno and attempt registration only once.
python3 -IB - "$2" <<'PY'
from pathlib import Path
import sys
d=Path(sys.argv[1])
for file,prior,after in [
    ('Kbuild',b'\tDHDCFLAGS += -DDHD_MODULE_INIT_FORCE_SUCCESS\n',b''),
    # All four DHD PCIe paths use do-while with a post-decrement.
    ('Kbuild', b'-DPOWERUP_MAX_RETRY=1\n', b'-DPOWERUP_MAX_RETRY=0\n'),
    # No fallback to a shared address, an unidentified board, or default
    # calibration. Accept only a provisioned ROW pair in this research build.
    ('dhd_custom_google.c', b'if (!mac_addr) {',
     b'if (!mac_addr || (size != 13 && size != 18) || mac_addr[size - 1]) {'),
    ('dhd_custom_google.c', b'if (!mac_found) {', b"""
	if (mac_found) {
		char expected[18];
		snprintf(expected, sizeof(expected), size == 13 ? "%pm" : "%pM", mac);
		if (strncasecmp(expected, mac_addr, size))
			return -EINVAL;
	}
	if (!mac_found) {"""),
    ('dhd_custom_google.c', b'if (mac[0] & 2) {',
     b'if ((mac[0] & 3) || !(mac[0] | mac[1] | mac[2] | mac[3] | mac[4] | mac[5])) {'),
    ('dhd_custom_google.c', b'\tdhd_wlan_init_mac_addr();\n', b''),
    ('dhd_custom_google.c', b'\tdhd_wlan_init_hardware_info();\n', b''),
    ('dhd_custom_google.c', b'\twlan_reg_on = of_get_named_gpio(root_node,', b"""
	if (!of_device_is_available(root_node) || dhd_wlan_init_mac_addr())
		return -EINVAL;
	dhd_wlan_init_hardware_info();
	if (strcmp(val_sku, "ROW") || strcmp(val_revision, "MP1.0"))
		return -ENODEV;

	wlan_reg_on = of_get_named_gpio(root_node,"""),
    ('dhd_custom_google.c', b'#ifdef USE_CID_CHECK\n\tsetbit(&platform_hw_info.avail_bmap, NO_EXT_NAME);\n#endif',
     b'/* NI-05.2: no unsuffixed calibration fallback */'),
    ('dhd_custom_google.c', b'if (!isset(&platform_hw_info.avail_bmap, i)) {',
     b'if (i != SKU_ONLY || !isset(&platform_hw_info.avail_bmap, i)) {'),
    ('dhd_linux.c', b'\t\tapply_clm = clm_path;',
     b'\t\tret = BCME_ERROR;\n\t\tgoto done;'),
    ('dhd_pcie.c', b'" Download default NVRAM file.\\n", __FUNCTION__));',
     b'" Refusing to start.\\n", __FUNCTION__));\n\t\treturn BCME_ERROR;'),
    ('dhd_linux.c', b'_dhd_module_init(void)\n{\n\tint err;\n\tint retry = POWERUP_MAX_RETRY;',
     b'_dhd_module_init(void)\n{\n\tint err;\n\tint retry = 0;')]:
    f=d/file
    data=f.read_bytes()
    if data.count(prior)!=1:
        raise ValueError(file)
    f.write_bytes(data.replace(prior,after))
PY
