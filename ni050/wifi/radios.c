// SPDX-License-Identifier: GPL-2.0-only
// Build a Bluetooth-only derivative of the Wi-Fi DTB with Kbuild's libfdt.
#include <stdio.h>
#include <libfdt.h>

static unsigned char blob[512 * 1024] __attribute__((aligned(8)));
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "DT check failed: %s\n", #x); exit(1); } } while (0)
#define SOC "/soc@0/"
#define PCIE1 SOC "pcie@14520000"
#define UART SOC "usi@175b00c0/serial@175b0000"
#define BT UART "/bluetooth"

static int node(const char *path)
{
	int n = fdt_path_offset(blob, path);
	CHECK(n >= 0);
	return n;
}

static void status(const char *path, const char *value)
{
	int size;
	const char *p = fdt_getprop(blob, node(path), "status", &size);
	CHECK(p && size == strlen(value) + 1 && !memcmp(p, value, size));
}

static void set(const char *path, const char *value)
{
	CHECK(!fdt_setprop_string(blob, node(path), "status", value));
	status(path, value);
}

static uint32_t cell(const char *path, const char *name, int count, int i)
{
	int size;
	const fdt32_t *p = fdt_getprop(blob, node(path), name, &size);
	CHECK(p && size == 4 * count);
	return fdt32_to_cpu(p[i]);
}

static void common(void)
{
	status(SOC "pcie@11920000", "disabled");
	status(SOC "ufs@14700000", "disabled");
	status(SOC "phy@14704000", "disabled");
	status("/regulator-1", "disabled");
	status(UART, "okay");
	CHECK(node("serial16") == node(UART));
	CHECK(!fdt_node_check_compatible(blob, node(BT), "brcm,bcm4389-bt"));
	CHECK(cell(BT, "max-speed", 1, 0) == 4000000);
	CHECK(cell("/wlan", "ch-num", 1, 0) == 1);
	const unsigned spi[] = {0, 509, 4, 0};
	for (int i = 0; i < 4; i++) {
		CHECK(cell(PCIE1, "interrupts", 4, i) == spi[i]);
		CHECK(cell(PCIE1, "interrupt-map", 9, i + 5) == spi[i]);
	}
	CHECK(!fdt_node_check_compatible(blob,
		fdt_node_offset_by_phandle(blob, cell(PCIE1, "interrupt-map", 9, 4)), "arm,gic-v3"));
}

int main(int argc, char **argv)
{
	CHECK(argc == 3);
	FILE *in = fopen(argv[1], "rb");
	CHECK(in);
	size_t n = fread(blob, 1, sizeof(blob), in);
	CHECK(feof(in) && !ferror(in) && n > sizeof(struct fdt_header));
	CHECK(!fclose(in));
	CHECK(!fdt_check_header(blob) && n == fdt_totalsize(blob));
	CHECK(!fdt_open_into(blob, blob, sizeof(blob)));
	common();
	status(PCIE1, "okay");
	status(BT, "disabled");
	set(PCIE1, "disabled");
	set("/wlan", "disabled");
	set("/regulator-wlan-en", "disabled");
	set(BT, "okay");
	CHECK(!fdt_pack(blob));
	common();
	n = fdt_totalsize(blob);
	FILE *out = fopen(argv[2], "wb");
	CHECK(out && fwrite(blob, 1, n, out) == n && !fclose(out));
	return 0;
}
