#include "power.c"
#include <assert.h>
#include <stdio.h>
int main(void) {
  struct live l = {0};
  struct zone_snapshot snapshot = {0};
  for (int z = 0; z < 6; z++) {
    snprintf(snapshot.node[z], sizeof snapshot.node[z], "thermal_zone%d", z);
    l.zone[z] = 40000 + z;
    assert(logged_temp(&l, &snapshot, snapshot.node[z], zone_names[z], "/dev/null") == 40000 + z);
    assert(logged_temp(&l, &snapshot, snapshot.node[z], "other", "/dev/null") == NA);
    assert(logged_temp(&l, &snapshot, "thermal_zone91", zone_names[z], "/dev/null") == NA);
  }
  l.zone[1] = NA;
  assert(logged_temp(&l, &snapshot, snapshot.node[1], zone_names[1], "/dev/null") == NA);
  for (int z = 0; z < 6; z++)
    l.zone[z] = 40000;
  l.temp = 419;
  l.peak = 69999;
  l.battery = 16;
  l.avail = 65536;
  assert(policy(&l) == NONE && !l.limited);
  assert(!mask341(&l));
  l.temp = 420;
  assert(mask341(&l)==4);
  l.zone[0]=90000;
  assert(mask341(&l)==(4|128));
  l.zone[0]=40000;
  assert(policy(&l) == NONE && l.limited);
  l.temp = 459;
  assert(policy(&l) == NONE && l.limited);
  l.temp = 460;
  assert(policy(&l) == BATTERY_HOT);
  l.temp = 350;
  for (int z = 0; z < 6; z++) {
    l.peak = l.zone[z] = 70000;
    assert(policy(&l) == NONE && l.limited == (z >= 3));
    assert(mask341(&l) == (z < 3 ? 0 : (128u << z)));
    if (z < 3) {
      l.peak = l.zone[z] = 89999;
      assert(policy(&l) == NONE && !l.limited);
      l.zone[z] = 90000;
      assert(policy(&l) == NONE && l.limited);
      assert(mask341(&l) == (128u << z));
    }
    l.zone[z] = NA;
    assert(policy(&l) == NONE && l.limited);
    l.zone[z] = 40000;
  }
  l.peak = 90000;
  assert(policy(&l) == SOC_HOT);
  l.peak = 39000;
  l.battery = 15;
  assert(policy(&l) == EMPTY);
  l.battery = 90;
  l.avail = 65535;
  assert(policy(&l) == LOW_RAM);
  l.avail = 5000000;
  for (int z = 0; z < 4; z++) {
    l.zone[z] = NA;
    assert(mask341(&l)==(8u<<z));
    assert(policy(&l) == NONE && l.limited);
    l.zone[z] = 40000;
  }
  l.battery = NA;
  assert(policy(&l) == NONE && l.limited);
  l.battery = 95;
  l.temp = NA;
  assert(policy(&l) == NONE && l.limited);
  int v[60];
  for (int i = 0; i < 60; i++)
    v[i] = NA;
  for (int i = 0; i < 9; i++)
    v[i] = -534;
  assert(energy_mean(v, 9, 10) == NA);
  v[9] = -534;
  assert(energy_mean(v, 10, 10) == -534);
  for (int i = 10; i < 30; i++)
    v[i] = 120;
  assert(energy_mean(v, 30, 30) == -98);
  assert(energy_mean(v, 30, 60) == NA);
  for (int i = 30; i < 60; i++)
    v[i] = 100;
  assert(energy_mean(v, 0, 60) == 1);
  v[0] = NA;
  assert(energy_mean(v, 1, 60) == NA);
  puts("PASS thermal safety boundaries, missing signals, signed "
       "10/30/60-sample windows and wrap");
}
