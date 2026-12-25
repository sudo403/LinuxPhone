# Регрессия NI-03.4.2 → NI-03.5 → NI-03.5.1

Исходный diff: 63 файла, 1407 добавлений, 127 удалений. Критическая дельта:
watch35/thermal35/thread35, shared ring192, N32 thermal/flight/leaders/budget,
новый worker и CPUFreq writes. handoff.h и wire33.h между03.4.2 и03.5 неизменны.
startup341 имеет4 добавления/3 удаления, perf32 добавляет7 строк, supervisor4.
Изменение namespace не является доказанной новой регрессией; см. root-cause report.

Новые policy writes проверялись слишком рано, а отказ становился sticky. Графика
при этом не блокировалась. В NI-03.5.1 обе ошибки исправлены; новые worker exits
проверяются и сохраняются отдельно. Плановый zero-exit startup observer после
40 probe/100 desktop samples разрешён; ранний exit0 и exit/signal ошибки — отказ. Независимые процессы и privilege модель,
атомарные ring indices и publish-after-copy сохранены. Переходы systemd/PID1,
старые timers и аварийные температуры не заменялись.

Ring80 занимает12.8KiB на стеке worker, shared ring192 —30KiB. OOM в доставленном
журнале не наблюдался, но позднее событие не исключено. Сканы процессов ограничены;
нет необ bounded очередей или ожидания USB в safety. ASan/UBSan, PTY и60s фактических
watch35/observe341/pump не воспроизвели reset, выход за пределы или ring loss.
Полный аппаратный GS101 boot этим не доказан.

Все файлы local checks/immutable-runtime.json, включая фактический
/usr/libexec/phosh, phoc, Mesa/Panfrost и nura-probe, совпадают с03.4.2.
Kernel/vendor/DT pins сравниваются release31.sh побайтно. Graphics stack не заменён.

## Полный исходный git diff --stat

```text
 .../lab/interactive/CPU_POWER_MANAGEMENT.md        |  29 +++
 oriole-safe-a2/lab/interactive/ELIGIBILITY.md      |   4 +-
 oriole-safe-a2/lab/interactive/FIRST_TRIAL.md      |  17 +-
 oriole-safe-a2/lab/interactive/FRAME_PACING.md     |   9 +
 .../lab/interactive/GPU_DISPLAY_COMPATIBILITY.md   |   2 +-
 oriole-safe-a2/lab/interactive/GPU_PERFORMANCE.md  |  11 ++
 .../lab/interactive/KNOWN_LIMITATIONS.md           |   8 +
 oriole-safe-a2/lab/interactive/PHOSH_STABILITY.md  |  13 ++
 oriole-safe-a2/lab/interactive/RECOVERY.md         |   6 +-
 oriole-safe-a2/lab/interactive/REPORT-035.md       |  26 +++
 oriole-safe-a2/lab/interactive/TELEMETRY.md        |  12 ++
 oriole-safe-a2/lab/interactive/TEST_REPORT.md      |  40 ++--
 oriole-safe-a2/lab/interactive/THERMAL_ANALYSIS.md |  37 ++++
 oriole-safe-a2/lab/interactive/WALLPAPER_FIX.md    |  14 ++
 oriole-safe-a2/lab/interactive/desktop/env.sh      |   2 +-
 oriole-safe-a2/lab/interactive/diag.h              |   4 +
 oriole-safe-a2/lab/interactive/diagnosis35.py      | 137 +++++++++++++
 oriole-safe-a2/lab/interactive/eligibility341.py   |  34 +++-
 oriole-safe-a2/lab/interactive/env.sh              |   2 +-
 oriole-safe-a2/lab/interactive/flight35.h          | 218 +++++++++++++++++++++
 oriole-safe-a2/lab/interactive/gate34.py           |   4 +-
 oriole-safe-a2/lab/interactive/host03/session.py   |   4 +-
 oriole-safe-a2/lab/interactive/images.json         |   2 +-
 oriole-safe-a2/lab/interactive/launcher.py         |  38 ++--
 .../lab/interactive/mobile/bin/nura-monitor        | 117 +++++++++--
 .../lab/interactive/mobile/bin/nura-session        |   1 +
 .../lab/interactive/mobile/bin/nura-tasks          |  13 +-
 oriole-safe-a2/lab/interactive/mobile/compile.sh   |   2 +-
 .../lab/interactive/mobile/desktop342/nura-shell   |   7 +-
 .../lab/interactive/mobile/desktop35/hud.c         | 107 ++++++++++
 .../lab/interactive/mobile/desktop35/layer.xml     |  22 +++
 .../lab/interactive/mobile/desktop35/scenes.py     |  21 ++
 oriole-safe-a2/lab/interactive/mobile/install35.sh |  35 ++++
 oriole-safe-a2/lab/interactive/monitor.py          |   2 +-
 oriole-safe-a2/lab/interactive/nura-run            |   2 +-
 oriole-safe-a2/lab/interactive/overview35.py       |  30 +++
 oriole-safe-a2/lab/interactive/pack.py             |   2 +-
 oriole-safe-a2/lab/interactive/perf32.h            |   7 +
 oriole-safe-a2/lab/interactive/publish34.sh        |  12 +-
 oriole-safe-a2/lab/interactive/qmp03.py            |   2 +-
 oriole-safe-a2/lab/interactive/release31.sh        |   6 +-
 oriole-safe-a2/lab/interactive/repack03.sh         |   2 +-
 oriole-safe-a2/lab/interactive/report.py           |  27 ++-
 oriole-safe-a2/lab/interactive/reproduce35.sh      |  25 +++
 oriole-safe-a2/lab/interactive/root03.digest       |   2 +-
 oriole-safe-a2/lab/interactive/startup341.h        |   7 +-
 oriole-safe-a2/lab/interactive/supervisor.c        |   4 +
 oriole-safe-a2/lab/interactive/test03.sh           |   3 +
 oriole-safe-a2/lab/interactive/test32.py           |   2 +-
 oriole-safe-a2/lab/interactive/test34.py           |   2 +-
 oriole-safe-a2/lab/interactive/test341.py          |   8 +-
 oriole-safe-a2/lab/interactive/test35.c            |  93 +++++++++
 oriole-safe-a2/lab/interactive/test35.py           |  39 ++++
 oriole-safe-a2/lab/interactive/thermal35.h         | 141 +++++++++++++
 oriole-safe-a2/lab/interactive/thread35.h          |  67 +++++++
 oriole-safe-a2/lab/interactive/touch32.py          |   2 +-
 oriole-safe-a2/lab/interactive/transition_test.py  |  12 +-
 oriole-safe-a2/lab/interactive/ui.c                |  12 +-
 oriole-safe-a2/lab/interactive/usb.c               |  10 +
 oriole-safe-a2/lab/interactive/usb_pty.c           |   2 +
 oriole-safe-a2/lab/interactive/usb_pty.py          |   1 +
 oriole-safe-a2/lab/interactive/vm03.sh             |   4 +-
 oriole-safe-a2/lab/interactive/vmwire03.py         |   8 +-
 63 files changed, 1407 insertions(+), 127 deletions(-)
```
