# Регрессии и сохранённые компоненты

Изменения ограничены thermal35.h, flight35.h, supervisor pending admission,
узким X352 снимком в diag/ACM/monitor, Power presentation и анализатором,
версионными gates/paths, тестами и упаковкой. Новых процессов/зависимостей нет.

nura.sqfs совпадает побайтно с NI-03.5.1: это одновременно сохраняет Mesa,
Panfrost, Phoc, Phosh, nura-probe, Firefox, Monitor, wallpapers, systemd units
и неизменённый18s diagnostic script. Image/Image.lz4/kernel.config, DTB/DTBO,
vendor_boot/vendor ramdisk и bootconfig дополнительно сравниваются напрямую.
Нет повторной перекомпиляции или глобального аудита этих компонентов.

Новая логика не повышает temperature thresholds/voltage и не меняет UFS,
разделы, slots, bootloader, зарядку/аккумулятор или полномочия.
Тестовые QEMU/sysfs models недоступны в phone runtime; режимов bypass нет.
Нет фиксированного timer завершения рабочего стола. Safety/input chord,
датчики и межсеансовые gates сохранены.

Физическая цель352 — полный Power Probe с корректным NORMAL/WARM/NORMAL.
Эта цель требует нового отдельного испытания владельца; офлайн PASS её не подменяет.
