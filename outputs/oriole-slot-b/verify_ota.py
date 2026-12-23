#!/usr/bin/env python3
"""Офлайн-проверка точной копии Full OTA Pixel 6 A2. Не обращается к телефону."""
import base64
import hashlib
import os
import stat
import sys
import zipfile

NAME = "oriole-ota-cp3a.261005.002.a2-94d06f15.zip"
SHA = "94d06f15543d16179beb9d770393a4699602e3d7f18acf9915f09a8f89eee8ac"
SIZE = 2996461745
METADATA = {
    "ota-type": "AB",
    "pre-device": "oriole",
    "post-build": "google/oriole/oriole:17/CP3A.261005.002.A2/16701390:user/release-keys",
    "post-build-incremental": "16701390",
    "post-security-patch-level": "2026-10-05",
    "post-timestamp": "1792723369",
}

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def read_pairs(archive, name):
    rows = archive.read(name).decode("utf-8").splitlines()
    pairs = [row.split("=", 1) for row in rows if row]
    data = dict(pairs)
    check(len(data) == len(pairs), "Повтор поля в " + name)
    return data

def verify(path):
    check(stat.S_ISREG(os.lstat(path).st_mode), "Нужен обычный файл ZIP")
    with open(path, "rb") as f:
        saved = os.fstat(f.fileno())
        check(saved.st_size == SIZE, "Неверный размер")
        h = hashlib.sha256()
        while chunk := f.read(8 << 20):
            h.update(chunk)
        check(h.hexdigest() == SHA, "SHA-256 не совпал с каталогом Google")
        with zipfile.ZipFile(f) as z:
            check(len(set(z.namelist())) == len(z.namelist()), "Повтор файла в ZIP")
            data = read_pairs(z, "META-INF/com/android/metadata")
            for key, wanted in METADATA.items():
                check(data.get(key) == wanted, "Неверное поле " + key)
            for key in ("pre-build","pre-build-incremental","serialno","ota-wipe","ota-downgrade"):
                check(not data.get(key), "Неожиданное поле " + key)
            props = read_pairs(z, "payload_properties.txt")
            check(props.get("POWERWASH","0") == "0", "Запрошен сброс")
            with z.open("payload.bin") as payload:
                prefix = payload.read(int(props["METADATA_SIZE"]))
                check(prefix[:4] == b"CrAU", "Неизвестный формат payload")
                h = hashlib.sha256(prefix)
                check(base64.b64encode(h.digest()).decode() == props["METADATA_HASH"], "METADATA_HASH")
                while chunk := payload.read(8 << 20):
                    h.update(chunk)
                check(payload.tell() == int(props["FILE_SIZE"]), "FILE_SIZE")
                check(base64.b64encode(h.digest()).decode() == props["FILE_HASH"], "FILE_HASH")
        now = os.fstat(f.fileno())
        check((saved.st_size,saved.st_mtime_ns)==(now.st_size,now.st_mtime_ns), "Файл изменился")
    print("OK", SHA, NAME)
    print("Совпадают ZIP, метаданные и payload. Проверка Recovery на устройстве остаётся обязательной.")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("python3 verify_ota.py /путь/к/" + NAME)
    try:
        verify(sys.argv[1])
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit("СТОП — " + str(exc))
