#!/bin/sh
# Runs at the end of an apk transaction that changed /usr/lib/modules. apk removes the files of an old kernel package
# only after its post-upgrade script, so the modules of the running kernel are put back here (saved by pre-upgrade),
# with a fresh modules.dep. After an A/B fallback the old kernel needs them.
r=$(uname -r)
k=/var/lib/oriole-kernel/keep
if [ ! -d "/usr/lib/modules/$r" ] && [ -d "$k/$r" ]; then
	cp -a "$k/$r" /usr/lib/modules/ && depmod "$r"
fi
exit 0
