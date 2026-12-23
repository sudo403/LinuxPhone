mkdir -p /tmp/gp; for l in coreelements isomp4 matroska videoparsersbad debugutilsbad video4linux2 mpegtsdemux libav playback app typefindfunctions videoconvertscale videorate; do ln -sf /usr/lib/gstreamer-1.0/libgst$l.so /tmp/gp/ ; done
export GST_PLUGIN_SYSTEM_PATH_1_0=/tmp/gp GST_REGISTRY_1_0=/tmp/reg.bin GST_REGISTRY_FORK=no
