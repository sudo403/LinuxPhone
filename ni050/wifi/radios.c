// SPDX-License-Identifier: GPL-2.0-only
// Verify the immutable dual-radio DTB with the matching libfdt.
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

static void enabled(const char *path)
{
	int size;
	if (fdt_getprop(blob, node(path), "status", &size))
		status(path, "okay");
	else
		CHECK(size == -FDT_ERR_NOTFOUND);
}

static uint32_t cell(const char *path, const char *name, int count, int i)
{
	int size;
	const fdt32_t *p = fdt_getprop(blob, node(path), name, &size);
	CHECK(p && size == 4 * count);
	return fdt32_to_cpu(p[i]);
}

static void gpio(const char *path, const char *prop, const char *bank, unsigned pin, unsigned flags)
{
	int n = fdt_node_offset_by_phandle(blob, cell(path, prop, 3, 0));
	CHECK(n >= 0 && !strcmp(fdt_get_name(blob, n, NULL), bank));
	CHECK(cell(path, prop, 3, 1) == pin && cell(path, prop, 3, 2) == flags);
}

static void rail(const char *prop, const char *expected)
{
	int n = fdt_node_offset_by_phandle(blob, cell(PCIE1, prop, 1, 0));
	int len;
	const char *name = fdt_getprop(blob, n, "regulator-name", &len);
	CHECK(name && len == strlen(expected)+1 && !memcmp(name, expected, len));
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
	CHECK(argc == 2);
	FILE *in = fopen(argv[1], "rb");
	CHECK(in);
	size_t n = fread(blob, 1, sizeof(blob), in);
	CHECK(feof(in) && !ferror(in) && n > sizeof(struct fdt_header));
	CHECK(!fclose(in));
	CHECK(!fdt_check_header(blob) && n == fdt_totalsize(blob));
	CHECK(!fdt_open_into(blob, blob, sizeof(blob)));
	common();
	status(PCIE1, "okay");
	enabled(BT);
	enabled("/wlan");
	enabled("/regulator-wlan-en");
	CHECK(!fdt_node_check_compatible(blob, node(PCIE1), "google,gs101-pcie"));
	CHECK(!fdt_node_check_compatible(blob, node("/wlan"), "android,bcmdhd_wlan"));
	CHECK(cell(PCIE1, "linux,pci-domain", 1, 0) == 0);
	CHECK(cell(PCIE1, "num-lanes", 1, 0) == 1);
	CHECK(cell(PCIE1, "max-link-speed", 1, 0) == 2);
	gpio(PCIE1, "reset-gpios", "gph2-gpio-bank", 0, 1);
	gpio("/regulator-wlan-en", "gpio", "gpp14-gpio-bank", 2, 0);
	gpio("/wlan", "wl_host_wake", "gpa7-gpio-bank", 0, 0);
	CHECK(cell("/regulator-wlan-en", "startup-delay-us", 1, 0) == 200000);
	rail("vdd085-supply", "vdd085_pcie1");
	rail("vdd18-supply", "vdd18_pcie1");
	for (int i = 0; i < 38; i += 2)
		CHECK(fdt_node_offset_by_phandle(blob, cell(PCIE1, "clocks", 38, i)) ==
		      node(SOC "clock-controller@14400000"));
	CHECK(cell(PCIE1, "samsung,pmu-syscon", 2, 1) == 0x3ec4);
	CHECK(fdt_node_offset_by_phandle(blob, cell(PCIE1, "vpcie-supply", 1, 0)) ==
	      node("/regulator-wlan-en"));
	return 0;
}
