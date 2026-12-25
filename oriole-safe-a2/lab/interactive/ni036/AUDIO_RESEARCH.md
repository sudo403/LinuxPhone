# NI-03.6 — карта звука Pixel 6 / oriole

## Вывод

Это не один стандартный desktop codec: путь включает **Google AoC DSP/ASoC**, DAI/микрофонные маршруты и **два Cirrus CS35L41** усилителя динамиков. В локальном DT также присутствует **CS40L25A haptics**, его нельзя выдавать за основной аудиокодек. Точная микрофонная капсула/BOM и отдельный физический routing разговорного динамика по изученным source не установлены: не угадывать модель и не объявлять их проверенными.

Физические усилители не активировались, звук/микрофон не имеют NI-03.6 PASS. Подготовка software stack допустима, автоматический запуск наследуемого `oriole-audio` — нет: он может прочитать persist и включить усилители, что противоречит текущей RAM/UFS-disabled границе.

## Карта зависимостей

| Слой | Источник и назначение |
|---|---|
| AoC endpoints и sound card | `work/ni03/linux/arch/arm64/boot/dts/exynos/google/gs101-oriole-audio.dtsi:24–55`: PCM, voice, compress, nohost, voip, incall и `google-aoc-snd-card`. ALSA card не появляется только от установки PipeWire. |
| Speaker DAI / усилители | тот же файл:896–933,951–1000: CS35L41 left/right, SPI до 25 МГц, ссылки DAI и DSP protection firmware. Два разных channel tuning файла нельзя заменить одним произвольным. |
| Haptics | `gs101-pixel-common.dtsi:771–800`: `cirrus,cs40l25a`, ASP приходит от AoC, REFCLK GPIO2 от PMIC 32 кГц; это отдельный haptic endpoint. |
| Kernel/AoC | `drivers/soc/google/Makefile:2–5`: WC_MBOX, AOC_DRIVER, GSA_AOC, AOC_ALSA; source наличие не означает включение этих symbols. В NI-03.5.2 kernel.config совпадений AOC нет. |
| Kernel/ALSA | `outputs/oriole-interactive-03.5.2/kernel.config:4841–4844`: CS35L41/lib/SPI=m, I2C выключен; :4626 USB_AUDIO=m. Требуется совпадающий kernel module set. |
| Firmware | `oriole-android-parts/manifest/packages/firmware-google-oriole-audio.json`: `aoc.bin`, CS35L41 spk-prot/cali/diag `.wmfw` и channel `.bin`, board-specific cirrus symlinks, stock-private. |
| Calibration/protection | `oriole-audio/src/oriole-audio:79–100,101–118,132–169`: загрузка protection DSP, чтение speaker.cal из persist, выставление gain. Это существующий prototype script, **не разрешённый NI-03.6 startup**. |
| Userspace | PipeWire + ALSA backend, WirePlumber policy, UCM/profile для реальной card; микрофон, медиа, VOIP и телефонные маршруты требуют разных правил. |

Полные локальные пути отсчитываются от `~/Apps/LinuxPhone`. В inherited README `oriole-audio/README.md:18–39` явно описаны /dev/acd-*, card googleaocsndcar, calibration и Android Waves library. Историческое заявление о работоспособности — не физический результат этой сборки.

## Google source и Android HAL

[Google общий AoC DT](https://android.googlesource.com/kernel/devices/google/gs101/+/e454cd09e0e79d26dae1b989c455fddbdb829f48/dts/gs101-audio.dtsi) определяет специальные Google sound endpoints. [Raven/Oriole audio DT](https://android.googlesource.com/kernel/devices/google/gs101/+/a9b5edb4a1af922091683feff8f7804ec6986aea/dts/gs101-raviole-audio.dtsi) задаёт CS35L41 и haptics. [device.mk](https://android.googlesource.com/device/google/gs101/+/618a45087f9101a20774926489619df28e4c593f/device.mk) включает Android audio implementations и calibration tooling.

PipeWire не исполняет Android Audio HAL. При самостоятельном ALSA-порте нужны эквивалентные kernel interfaces, корректный firmware service lifecycle, mixer routes, защита DSP и ограничения уровней. Перенос Google/Waves blobs или bionic runtime без анализа лицензии/ABI не считается готовой интеграцией. GSA/AoC firmware-loading dependencies должны использовать штатные проверенные механизмы; изменения защит и обход firmware authentication не рассматриваются.

Точные производительские microphone/eartpiece модели, динамический список ALSA controls и route correctness пока неизвестны. Они требуют отдельной разрешённой физической диагностики с muted outputs. Наличие строки MAX98357A/dummy codec в DT не является доказательством установки такого дискретного чипа на плате.

## Безопасная подготовка и порядок допуска

Основной RAM образ сохраняет динамики выключенными. Не устанавливать системный автозапуск старых `oriole-audio`/speaker-tuning units: кроме физических воздействий там есть persist-read и длительно работающий watcher. Персональная factory speaker calibration не публикуется, не синтезируется и не заменяется чужой. Без подтверждённой protection firmware/лимитов физический speaker test заблокирован.

Для отдельного эксперимента: закрепить source/config/DTB+modules hashes; получить разрешённые точные blobs; проверить AoC readiness/ASoC enumeration без playback; выверить muted controls и channel calibration; только затем специально разрешённый низкоуровневый аппаратный тест с bounded duration/уровнем и аварийным mute. Микрофонный capture имеет отдельное согласие/приватное хранение; BT HFP/SCO не равно PCM playback.

**USB Audio** — предпочтительный первый независимый звуковой путь: стандартный ALSA `snd-usb-audio`, PipeWire/WirePlumber без встроенных amp/калибровки. Но USB-C уже занят gadget NCM/ACM, поэтому внешний USB DAC требует отдельной проверки host-role/питания/hub и может конфликтовать с диагностическим кабелем. Доступный CONFIG_SND_USB_AUDIO=m не доказывает, что такой физический сценарий работает одновременно. Loopback/null sink проверяет software graph, но не аудиосигнал телефона.

До/после будущей активации измерять CPU/IRQ/RAM, idle DSP power, температуру, xruns и частоту reconnect. В этой работе только ограниченные source/manifest чтения; kernel/DT/радио/амп/демоны не менялись, физические измерения не заявлены. Лицензия private payload и ограничения публичного образа — см. [Google factory terms](https://developers.google.com/android/images).
