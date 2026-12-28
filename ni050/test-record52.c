// Only a synthetic public key pattern. No keypair or device needed.
#include "../oriole-safe-a2/lab/interactive/record52.h"
#include <assert.h>
int main(void) {
  char record[1024];
  int fault=0;
  const char *tag="6,31,801,-;";
  const char *prefix="NURA_HOSTKEY ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI";
  for (int i=0;i<50;i++) {
    snprintf(record,sizeof record,"%s%s%.*s\n extra",tag,prefix,i,
             "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA");
    int n=record52(record,sizeof record,&fault);
    assert((n>0)==(i==43));
    if(n) assert(!strstr(record,"extra") && n==(int)strlen(record));
  }
  const char *messages[]={"NURA_HOSTKEY unknown","bt remote", "wlan0 station",
                           "ssid","Firmware up: op_mode=0x0001, MAC=private",
                           "Bluetooth: hci0: NI052 BT firmware 0395 active",
                           "NI04 cold 0","NI052 DHD rc=-19","Oops: private"};
  for (size_t i=0;i<sizeof messages/sizeof messages[0];i++) {
    snprintf(record,sizeof record,"%s%s\n",tag,messages[i]);
    int n=record52(record,sizeof record,&fault);
    assert((n>0)==(i>=4));
    if(n) assert(!strstr(record,"private") && n==(int)strlen(record));
    assert(fault==(i==8));
  }
  puts("PASS 50 key lengths, radio labels, privacy, cold, load and fault");
}
