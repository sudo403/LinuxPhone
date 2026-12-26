# NI-03.9 · Integrated Native Hardware Candidate

Ветка codex/nura-interactive-03.9, точная ревизия в REVISION, SHA-256 в SHA256SUMS. Основа b1f0beed → 7cb3c96e → d53ac743 и результаты исследования 4590c62d. Рабочее дерево ~/Apps/LinuxPhone/work/ni039/src, комплект ~/Apps/LinuxPhone/outputs/oriole-interactive-03.9. Не переносить отдельно от рабочего дерева, recovery и NI-03.6.1. Первый физический кандидат — неизменённая NI-03.6.1.

[Порядок владельца](PHYSICAL_TEST_PLAN.md) · [проверки](REGRESSION_REPORT.md) · [остановка](RECOVERY.md).

В oriole-safe-a2/lab/interactive/ni039 находятся kernel.sh (physical и virtual), build-root.sh, repack.sh, release.sh, suite.py, live.py, evidence.py и test_suite.py. Упаковка рассчитана на локальные проверенные зависимости и пустой выходной каталог. Скрипт research/native/run.py native --bundle --qualification ni039 использует только виртуальное ядро.

Shadow читает копию ACM в изоляции на ноутбуке. Непривилегированная служба в Linux снимает метаданные трижды без чтения температур. Источники решений — thermal35.h и CPUFreq351. Для новой архитектуры нет прав записи. На физическом устройстве не квалифицированы ни одна строка новой программы, аварийная эквивалентность Android, модель мощности, нативное переключение профилей или масштабирование GPU. PPD может остаться placeholder. Передачу управления Linux, разгон, смену частотных потолков, UFS, запись разделов и прошивку runner не выполняет.
