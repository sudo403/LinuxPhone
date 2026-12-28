"""Parse bounded NI050 records and emit a read-only evidence map. No block I/O."""
import argparse
import html
import json
import re
from pathlib import Path

# NI-05 Research, Android A2 by-name observations. sdX is not an LU number.
early = "bl1 pbl bl2 dram_train abl bl31 tzsw gsa ldfw dpm".split()
ab = "dtbo vendor_boot modem boot vbmeta vbmeta_system vbmeta_vendor pvmfw".split()
android = {
    "sda": "persist klog misc frp efs efs_backup modem_userdata metadata fips".split()
           + [f"{x}_{s}" for s in "ab" for x in ab] + ["super", "userdata"],
    "sdb": [x + "_a" for x in early],
    "sdc": [x + "_b" for x in early],
    "sdd": ["devinfo", "mfg_data"],
}
labels = set(sum(android.values(), [])) | {"unknown"}
factory = {"boot": 64 << 20, "vendor_boot": 64 << 20, "dtbo": 16 << 20,
           "super": 8531214336}
U64 = (1 << 64) - 1


def require(ok, err):
    if not ok:
        raise ValueError(err)


def parse(lines, virtual=False):
    # Refuse truncated or spliced captures. Ignore unrelated kmsg lines.
    def records():
        budget = 0
        for line in lines:
            budget += len(line)
            require(budget <= 8 << 20, "слишком длинный журнал")
            if "NI050 " not in line:
                continue
            fields = line.split("NI050 ", 1)[1].split()
            require(0 < len(fields) <= 8 and all(len(x) <= 24 for x in fields),
                    "повреждённая запись")
            if fields[0] == "ALLOW":
                continue
            yield fields
    stream = iter(records())

    def take(tag, n):
        r = next(stream, [])
        require(len(r) == n + 1 and r[0] == tag, f"ожидалась запись {tag}")
        return r[1:]

    def num(x):
        require(re.fullmatch("[0-9]{1,20}", x) and int(x) <= U64, "некорректное число")
        return int(x)

    manf, version, count = take("UFS", 3)
    require(re.fullmatch("[a-f0-9]{4}", manf) and re.fullmatch("[a-f0-9]{4}", version)
            and 1 <= num(count) <= 4, "неизвестная геометрия UFS")
    geometry = []
    for lun in range(num(count)):
        k, bs, blocks, boot = map(num, take("GEOMETRY", 4))
        require(k == lun and bs in (512, 1024, 2048, 4096) and blocks * bs <= U64
                and blocks > 3 + 2 * (16384 // bs) and boot <= 2, "недостоверная геометрия")
        geometry.append((bs, blocks, boot))
    disks = []
    for lun in range(num(count)):
        index, bs, blocks = map(num, take("LU", 3))
        require(index == lun and (bs, blocks) == geometry[lun][:2], "расхождение с дескриптором LU")
        r = next(stream, [])
        model = "нет данных"
        if r[:1] == ["MODEL"]:
            require(len(r) == 3 and num(r[1]) == lun and re.fullmatch("[A-Za-z0-9_]{1,16}", r[2]),
                    "ошибка MODEL")
            model = r[2]
            r = next(stream, [])
        require(r[:1] == ["GPT"] and len(r) == 4, "нет согласованной пары GPT")
        k, first, last = map(num, r[1:])
        width = 16384 // bs
        require(k == lun and width + 2 <= first <= last < blocks - width - 1, "границы GPT")
        parts = {}
        for r in stream:
            if r[0] == "END":
                require(len(r) == 3 and num(r[1]) == lun and num(r[2]) == len(parts),
                        "пропуск записей")
                break
            require(len(r) == 6 and r[0] == "PART" and r[-1] in labels, "ошибка PART")
            k, idx, lo, hi = map(num, r[1:5])
            require(k == lun and 1 <= idx <= 128 and idx not in parts
                    and first <= lo <= hi <= last, "границы раздела")
            parts[idx] = (lo, hi, r[-1])
        else:
            raise ValueError("нет конца таблицы")
        matches = [disk for disk, names in android.items() if
                   {i + 1: x for i, x in enumerate(names)} == {i: p[2] for i, p in parts.items()}]
        rows = []

        def add(kind, lo, hi, name="", idx=None):
            size = (hi - lo + 1) * bs
            ref = factory.get(re.sub("_[ab]$", "", name))
            rows.append(dict(kind=kind, start=lo, end=hi, name=name, number=idx, bytes=size,
                             factory=ref, delta=None if ref is None else size - ref))

        add("резерв", 0, first - 1, "LBA 0, GPT и резерв")
        cursor = first
        for idx, (lo, hi, name) in sorted(parts.items(), key=lambda pair: pair[1][0]):
            require(lo >= cursor, "пересечение")
            if lo > cursor:
                add("интервал", cursor, lo - 1, "назначение неизвестно")
            add("раздел", lo, hi, name, idx)
            cursor = hi + 1
        if cursor <= last:
            add("интервал", cursor, last, "назначение неизвестно")
        add("резерв", last + 1, blocks - 1, "резерв и GPT")
        disks.append(dict(lu=lun, boot=geometry[lun][2], model=model, bs=bs, blocks=blocks, usable=[first, last],
                          primary=[1, width + 1], backup=[blocks - width - 1, blocks - 1],
                          android_exact=matches, rows=rows))
    take("COMPLETE", 0)
    require(next(stream, None) is None, "повторное обнаружение или ошибка после окончания")
    return dict(source="модель" if virtual else "импорт журнала, источник не удостоверен",
                manufacturer_id=manf, version_bcd=version, disks=disks,
                bytes=sum(d["bs"] * d["blocks"] for d in disks), approved_bytes=0,
                virtual_ab="A2 ранее показывал COW и слот A", ota="текущая фаза неизвестна")


def render(data):
    esc = html.escape
    out = ['<!doctype html><html lang="ru"><meta charset="utf-8"><title>Nura · UFS</title>',
           '<style>body{max-width:74rem;margin:2rem auto;padding:0 2%;font:16px system-ui;'
           'color:#dce6f0;background:#10212d}table{width:100%;font-variant-numeric:tabular-nums}'
           'td,th{text-align:right;padding:.45em;border-bottom:1px solid #3f5468}'
           'td:first-child,th:first-child{text-align:left}strong{color:#ffc371}'
           'svg{width:100%;height:30px}h2{margin-top:2em}p{line-height:1.5}</style>',
           f'<h1>Карта UFS · {esc(data["source"])}</h1>',
           f'<p>Код производителя {data["manufacturer_id"]} · UFS BCD {data["version_bcd"]}'
           f' · Сумма доступных LU {data["bytes"]:,} Б</p>',
           '<p><strong>Разрешено для установки 0 Б.</strong> Жёлтым отмечены интервалы '
           'неизвестного назначения, серым резерв, бирюзовым разделы. '
           'Обе GPT и CRC согласованы по данным парсера. Историческое наблюдение Android A2 '
           'подтверждало слот A и COW. Текущая стадия OTA неизвестна.</p>']
    for d in data["disks"]:
        out.append(f'<h2>LU {d["lu"]} · {esc(d["model"])}</h2>'
                   f'<p>{d["blocks"]:,} блоков × {d["bs"]} Б · GPT {d["primary"]} и {d["backup"]}'
                   f' · совпадение имён и номеров A2 {", ".join(d["android_exact"]) or "отсутствует"}</p>')
        out.append('<svg viewBox="0 0 1000 30" preserveAspectRatio="none">')
        for r in d["rows"]:
            tint = {"резерв": "#718394", "интервал": "#ffc371", "раздел": "#54c5b2"}[r["kind"]]
            x = r["start"] * 1000 / d["blocks"]
            w = (r["end"] + 1 - r["start"]) * 1000 / d["blocks"]
            out.append(f'<rect x="{x}" width="{w}" height="30" fill="{tint}" stroke="#10212d" '
                       f'stroke-width=".4"><title>{esc(r["name"])}</title></rect>')
        out.append('</svg><table><tr><th>Область</th><th>Первый LBA</th><th>Последний LBA</th>'
                   '<th>Байты</th><th>Δ к образу A2, Б</th></tr>')
        for r in d["rows"]:
            delta = "—" if r["delta"] is None else f'{r["delta"]:+,}'
            out.append(f'<tr><td>{r["number"] or ""} {esc(r["name"])}</td><td>{r["start"]}</td>'
                       f'<td>{r["end"]}</td><td>{r["bytes"]:,}</td><td>{delta}</td></tr>')
        out.append('</table>')
    out.append('<p>Сравнение использует размеры образов A2 и шаблон super_empty, '
               'не подтверждает заводские границы или доступность интервалов.</p></html>')
    return "\n".join(out)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("records", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--virtual", action="store_true")
    args = cli.parse_args()
    require(args.records.is_file() and args.records.stat().st_size <= 8 << 20, "неверный журнал")
    with args.records.open() as f:
        result = parse(f, args.virtual)
    args.output.mkdir(exist_ok=False)
    (args.output / "layout.html").write_text(render(result))
    (args.output / "layout.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
