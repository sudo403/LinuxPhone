/* Gerätebaum-Eigenschaften aus eigenschaften.inc (von abgleich.sh aus der Stock-dtbo erzeugt) */
#include "ersatz.h"
struct e { const char *name; int n; u32 w[64]; };
static const struct e liste[] = {
#include "eigenschaften.inc"
};
static const struct e *suchen(const char *n)
{
	for (unsigned int i = 0; i < ARRAY_SIZE(liste); i++)
		if (!strcmp(liste[i].name, n)) return &liste[i];
	return 0;
}
int device_property_count_u32(struct device *d, const char *n) { const struct e *e = suchen(n); return e ? e->n : -EINVAL; }
int device_property_read_u32_array(struct device *d, const char *n, u32 *z, size_t a)
{
	const struct e *e = suchen(n);
	if (!e || a > (size_t)e->n) return -EINVAL;
	memcpy(z, e->w, a * sizeof(u32));
	return 0;
}
int device_property_read_u32(struct device *d, const char *n, u32 *z) { return device_property_read_u32_array(d, n, z, 1); }
