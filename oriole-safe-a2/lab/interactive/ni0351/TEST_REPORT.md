# Доступные офлайн-проверки

Телефон не использовался. Общий test03.sh прошёл:51 simulated transition cases,
9 launcher/network cases, PTY/reconnect/cable loss/partial writes, thermal/mount/
AVB safety, software GLES reference, G33+N32, H signals/timeouts, frame CRC,
mismatch/stride/modifier и строгие допуски. C tests используют ASan/UBSan.
Программный GLES не считается физическим Panfrost.

Дополнительные проверки прошли:

- test351.c: EROFS/EACCES/short/close/read, finite100ms/readback mismatch,
  задержанный readback, safe-lower rounding/external cap, partial transaction,
  missing attribute/governor/topology, NORMAL/WARM/THROTTLE/CRITICAL.
- ARM64 static код CPUFreq выполнялся в QEMU user-mode, не на GS101.
- test351_child.c: фактический decoder supervisor, unexpected worker exit0/7/
  SIGTERM и неcritical SIGKILL; запланированный observer exit после40/100 samples
  отличён от раннего exit0; stale thermal heartbeat закрывает admission.
- test351_power.py: настоящий shell с виртуальным временем,18s, отсутствие
  GPU invocation, denied caps и stale final sample закрывают допуск.
- test351_interaction.c:60s реальные watch35/observe341/ACM на RAM fixtures,
  flight60/consumed60/lost0/queue_max0/startup40/shared4745592B.
  Дополнительный180s combined test: реальные watch35/observe341/ACM и синтетические
  G0–G12/43jobs/48of64 первого кадра/отсутствующий второй; два bounded replay,
  flight179/consumed179/lost0/queue_max0, без выдуманного финального EXIT.
  Отдельные PTY/G33 тесты проверяют одновременно графический транспорт и N32.
- Семь физических журналов разобраны в отдельных каталогах, каждый исходный
  файл проверен SHA до/после. Проблемный сеанс: INTERRUPTED/G12/>=43jobs/
  0received mismatch/48of64/error16x3/Android VERIFIED/reset UNKNOWN.

## Одинаковый host microbenchmark data32

По3 прогона1000 вызовов, медиана CPU, одинаковый fixture; в03.5+ включена
дополнительная thermal telemetry. Это не измерение энергии физического телефона.

| Версия | CPU/1000 | Encoded bytes | Shared RAM |
|---|---:|---:|---:|
| 03.4.2 | 10.010ms | 65000 | 4713528B |
| 03.5 | 12.165ms | 220000 | 4744768B |
| 03.5.1 | 12.103ms | 220000 | 4745584B |

Окончательный shared размер03.5.1 после PID snapshot —4745592B (+824B против03.5).
Значимого роста стоимости data32 против03.5 в этом microbenchmark не видно;
полная нагрузка/энергия устройства остаются непроверенными. Новые C351 обычно
3/сек, S351 1/сек, плюс transitions/errors. Физическое сравнение требует новой
отдельной Power Probe, а не переноса результатов прежнего релиза.

Boot/initramfs собираются дважды и сравниваются побайтно. Kernel/vendor/DT и
runtime graphics pins сохранены. Промежуточные test/fixture ошибки сохранены
в локальных checks; PASS относится только к финальным успешным прогонам.
Полный systemd/GS101 boot не эмулируется ARM64 user-mode. Физический допуск закрыт.
