/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Offline register model only. No device or sysfs access. */
#include <assert.h>
#include <errno.h>
#include <stdio.h>
enum { S5M8767X, S2MPG10, S2MPS15X, S2MPS14X, S2MPS13X };
enum { S5M_RTC_STATUS=3, S5M_ALARM0_STATUS=2, S2MPS_ALARM0_STATUS=4 };
struct rtc_wkalrm { int pending; };
struct chip { unsigned *regmap_pmic; };
struct s5m_rtc_info { int device_type; unsigned *regmap; struct chip *s5m87xx; };
static unsigned addresses[32], last, calls;
static int error;
static int regmap_read(unsigned *base, unsigned reg, unsigned *value)
{
    assert(base==addresses && reg<32);
    calls++;
    last=reg;
    if (error) return -EIO;
    *value=base[reg];
    return 0;
}
#include "test.inc"

int main(void)
{
    struct chip chip={.regmap_pmic=addresses};
    struct s5m_rtc_info info={.device_type=S2MPG10,.s5m87xx=&chip};
    struct rtc_wkalrm a={0};
    unsigned prior_mismatches=0;

    assert(S2MPS14_REG_ST2==8 && S2MPG10_PMIC_INT3M==8 && S2MPG10_PMIC_STATUS2==13);
    for (unsigned status=0; status<256; status++) {
        addresses[13]=status;
        for (unsigned mask=0; mask<256; mask++) {
            addresses[8]=mask;
            calls=0;
            assert(!old_pending(&info,&a) && last==8 && calls==1);
            prior_mismatches += a.pending != !!(status&4);
            calls=0;
            assert(!s5m_check_pending_alarm_interrupt(&info,&a));
            assert(last==13 && calls==1 && a.pending==!!(status&4));
        }
    }
    assert(prior_mismatches==32768);
    error=1; a.pending=9;
    assert(s5m_check_pending_alarm_interrupt(&info,&a)==-EIO && a.pending==9);
    error=0;
    for (int i=S2MPS15X; i<=S2MPS13X; i++) {
        info.device_type=i;
        for (unsigned value=0; value<256; value++) {
            addresses[8]=value;
            assert(!s5m_check_pending_alarm_interrupt(&info,&a));
            assert(last==8 && a.pending==!!(value&4));
        }
    }
    puts("PASS S2MPG10 65536 mask/status pairs, before 32768 mismatches, after 0; I/O error and 768 sibling cases");
    return 0;
}
