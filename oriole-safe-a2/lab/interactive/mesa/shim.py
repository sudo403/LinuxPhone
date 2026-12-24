"""Build Mesa's offline DRM test double for ARM64 musl, outside the boot tree."""
import json
import re
import shlex
import subprocess
from pathlib import Path

# musl has one ABI for large files, so the extra glibc entry points alias
# the original symbols and cannot also be defined in the same source file.
text = Path("mesa-26.3.2/src/drm-shim/drm_shim.c").read_text()
text = re.sub(r'^.*(?:GET_FUNCTION_POINTER|REAL_FUNCTION_POINTER)\(\w+64\);.*$', '', text, flags=re.M)
text = re.sub(r'PUBLIC (?:FILE \*fopen64|int open64)[^;]+;', '', text)
text = re.sub(r'PUBLIC (?:int (?:fstat64|stat64)|struct dirent64 \*\nreaddir64|void \*\nmmap64).*?\n}',
              '', text, flags=re.S)
# musl declares the request as int. Pass through its unsigned 32-bit value.
text = text.replace("ioctl(int fd, unsigned long request, ...)", "ioctl(int fd, int request, ...)")
text = text.replace("drm_shim_ioctl(fd, request, arg)", "drm_shim_ioctl(fd, (unsigned)request, arg)")
Path("arm/shim.c").write_text(text)

commands = json.loads(Path("arm/compile_commands.json").read_text())
argv = shlex.split(next(x["command"] for x in commands if x["file"].endswith("/pan_model.c")))
argv = argv[:argv.index("-MD")]
argv += ["-I../mesa-26.3.2/include", "-Doff64_t=off_t", "-fno-color-diagnostics",
         "-I../mesa-26.3.2/src/drm-shim", "-I../sysroot/usr/include/libdrm",
         "-shared", "-fPIC", "-Wl,-z,defs", "-o", "../shim.so", "shim.c",
         "../mesa-26.3.2/src/drm-shim/device.c", "../mesa-26.3.2/src/panfrost/drm-shim/panfrost_noop.c",
         "src/util/libmesa_util.a", "src/c11/impl/libmesa_util_c11.a", "-ldrm", "-lstdc++", "-lz", "-lm"]
subprocess.run(argv, cwd="arm", check=True)
