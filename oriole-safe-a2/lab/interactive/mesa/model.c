#include "panfrost/model/pan_model.h"
#include <stdio.h>
#include <string.h>
int main(void) {
  unsigned id = 0x92020010;
  const struct pan_model *m = pan_get_model(id, 0, 20, 0);
  const struct pan_model *sibling = pan_get_model(0x92040010, 0, 6, 0);
  if (!m || !sibling || !strstr(m->name, "G78") || pan_arch(id) != 9 ||
      !m->quirks.no_crc || sibling->quirks.no_crc ||
      pan_get_model(id, 1, 20, 0) || pan_get_model(0x92fa0010, 0, 20, 0))
    return 1;
  printf("ARM64 Mesa model test 0x%x = %s, arch %u, no_crc=%d, G68 no_crc=%d, "
         "variant+unknown rejected\n",
         id, m->name, pan_arch(id), m->quirks.no_crc, sibling->quirks.no_crc);
  return 0;
}
