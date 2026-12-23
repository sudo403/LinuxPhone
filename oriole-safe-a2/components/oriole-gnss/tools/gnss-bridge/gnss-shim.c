// SPDX-License-Identifier: GPL-2.0
/*
 * libgnss-shim.so - Pixel 6 (postmarketOS), injected into Broadcom's gpsd via LD_PRELOAD.
 * (fake-sensorservice replaces Android's sensor service; a NULL from
 * AServiceManager_waitForService made gpsd loop forever.)
 */
/*
 * Samsung modem RIL (libsitril-gps.so): no rild under postmarketOS -> GpsOpen()
 * fails and gpsd aborts ("Failed to start RIL client", SIGABRT). Without a modem
 * "connected but silent" is enough: all four calls gpsd uses report
 * success; assistance data from the network then never arrives.
 */
int GpsOpen(void) { return 0; }
int GpsClose(void) { return 0; }
int RegisterCallback(void *a, void *b) { (void)a; (void)b; return 0; }
int RequestAGPS(void *a, int b) { (void)a; (void)b; return 0; }
