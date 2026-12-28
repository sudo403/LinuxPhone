"""Constrain the existing Pixel UART patch loader to the qualified factory HCD."""
from pathlib import Path
import hashlib
import sys
import json

folder = Path(__file__).resolve().parent
project = folder.parents[4]
part = project / 'oriole-android-parts/manifest/packages/firmware-google-oriole-bt.json'
expected = 'fe023ff8b2e775abd03228ae8ceeeee969c87f01e71b73826722a76b2adc3acb'
if hashlib.sha256(part.read_bytes()).hexdigest() != expected:
    raise ValueError('unexpected oriole BT manifest')
entry, = json.loads(part.read_text())['entries']
digest = bytes.fromhex(entry['sha256'])
firmware = entry['path'].split('firmware/')[1]


def once(s, a, b):
    if s.count(a) != 1:
        raise ValueError('unexpected kernel source at ' + a[:40])
    return s.replace(a, b)


def restrict(s):
    s = once(s, '#include <linux/efi.h>', '#include <crypto/sha2.h>\n#include <linux/efi.h>')
    s = once(s, 'static int btbcm_print_local_name(struct hci_dev *hdev)',
             'static int btbcm_print_local_name(struct hci_dev *hdev, bool verify_patch)')
    s = once(s, '''	bt_dev_info(hdev, "%s", (char *)(skb->data + 1));
	kfree_skb(skb);

	return 0;
}

struct bcm_subver_table''', '''	/* Local names and addresses do not belong in the USB trace. */
	if (verify_patch) {
		if (skb->len < 2 ||
		    !strnstr((char *)skb->data + 1, "[Baseline: 0395]", skb->len - 1)) {
			kfree_skb(skb);
			bt_dev_err(hdev, "NI052 BT post-reset patch check failed");
			return -EIO;
		}
		bt_dev_info(hdev, "NI052 BT firmware 0395 active");
	}
	kfree_skb(skb);

	return 0;
}

struct bcm_subver_table''')
    s = once(s, 'board_name = btbcm_get_board_name(&hdev->dev);',
             '''bool oriole = hdev->bus == HCI_UART && of_machine_is_compatible("google,gs101-oriole");

	board_name = btbcm_get_board_name(&hdev->dev);''')
    s = once(s, 'err = btbcm_print_local_name(hdev);',
             'err = btbcm_print_local_name(hdev, oriole && *fw_load_done);')
    s = once(s, '/* Read controller information */', '''if (oriole && !*fw_load_done && subver != BCM4389C1_SUBVER) {
		bt_dev_err(hdev, "NI052 BT incompatible UART ROM");
		return -ENODEV;
	}

	/* Read controller information */''')
    s = once(s, 'for (i = 0; i < fw_name_count; i++) {', '''
	if (oriole) {
		strscpy(fw_name[0], "%s", BCM_FW_NAME_LEN);
		fw_name_count = 1;
	}
	for (i = 0; i < fw_name_count; i++) {''' % firmware)
    key = ', '.join('0x%02x' % b for b in digest)
    s = once(s, 'err = btbcm_patchram_mode(hdev, fw, fast);','''if (oriole) {
			static const u8 expected[SHA256_DIGEST_SIZE] = { %s };
			u8 actual[SHA256_DIGEST_SIZE];

			sha256(fw->data, fw->size, actual);
			if (memcmp(actual, expected, sizeof(actual))) {
				bt_dev_err(hdev, "NI052 BT HCD digest mismatch");
				release_firmware(fw);
				kfree(fw_name);
				return -EBADMSG;
			}
		}
		err = btbcm_patchram_mode(hdev, fw, fast);''' % key)
    s = once(s, 'bt_dev_err(hdev, "BCM: firmware Patch file not found, tried:");',
             '''if (oriole) {
			kfree(fw_name);
			bt_dev_err(hdev, "NI052 BT factory HCD unavailable");
			return -ENOENT;
		}
		bt_dev_err(hdev, "BCM: firmware Patch file not found, tried:");''')
    s = once(s, '"BCM: Using default device address (%pMR)",\n				    &bda->bdaddr', '"BCM: default address"')
    s = once(s, '"BCM: Using EFI device address (%pMR)", &bdaddr', '"BCM: EFI address"')
    return s


def uart(s):
    s = once(s, '"BCM: BD_ADDR %pMR from /chosen/config",\n				    &ba',
             '"NI052 BT board address supplied"')
    s = once(s,'if (!err)\n				host_set_baudrate(hu, bcm->dev->oper_speed);',
             '''if (err)
				return err;
			host_set_baudrate(hu, bcm->dev->oper_speed);''')
    s = once(s,'if (!err)\n			host_set_baudrate(hu, speed);',
             '''if (err && bcm->dev && bcm->dev->wie_android)
			return err;
		if (!err)
			host_set_baudrate(hu, speed);''')
    s = once(s,'if (bcm->dev && bcm->dev->bdaddr_from_chosen)\n		bcm_get_chosen_bdaddr(hu->hdev);',
             '''if (bcm->dev && bcm->dev->bdaddr_from_chosen) {
		bcm_get_chosen_bdaddr(hu->hdev);
		if (!bacmp(&hu->hdev->public_addr, BDADDR_ANY) ||
		    !bacmp(&hu->hdev->public_addr, BDADDR_NONE))
			return -ENODATA;
	}''')
    return s


def prepare(k, overlay):
    for name, fn in [('btbcm.c', restrict), ('hci_bcm.c', uart)]:
        rel = Path('drivers/bluetooth')/name
        out = overlay / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        data = fn((k/rel).read_text())
        if out.exists() and out.read_text() != data:
            raise ValueError('refusing conflicting overlay')
        out.write_text(data)


if __name__ == '__main__':
    prepare(*map(Path, sys.argv[1:]))
