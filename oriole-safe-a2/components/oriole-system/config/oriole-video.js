// Pixel 6: let web pages choose video the phone decodes in hardware (oriole-system).
// The codec has no AV1. Firefox ESR 153 uses only the first codec it met in hardware, until it is restarted, so
// streams (Media Source Extensions) should all use the same one. Pages then take H.264. VP9 in plain files still works.
// These are defaults, about:config overrides them.
pref("media.av1.enabled", false);
pref("media.mediasource.vp9.enabled", false);
