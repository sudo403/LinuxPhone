# Сборка NI-03 на ноутбуке владельца

Рабочее дерево в work/ni03/src получено из b6de97f9ea1b5e53a055d50c16d5420dbe4d2c3f. Соглашения путей в lab/interactive/env.sh. Для повтора целиком используйте отдельную копию рабочей области с тем же относительным расположением. Никаких операций на устройстве не требуется. Нужны NDK 29.0.14206865, clang, lld, gcc, make, rsync, bwrap, Python 3 с Pillow и pyelftools, dtc, libdrm, cpio, lz4, openssl, avbtool, unpack_bootimg, архивы и кэши NI-02. На старте было 65 ГиБ свободно. Временные рабочие каталоги VM и независимых сборок занимают дополнительное место.

1. Сохранить проверенные рабочие каталоги ni02, no-ufs-avb, no-ufs, display-fix, live и build2, исходную oriole-live/nura.sqfs и выпуски timer7, display-fix, interactive-02. Нужны исходные локальные файлы подписи NI-02. Приватные ключи в выпуск и Git не входят. В новой области скопировать work/ni02/linux как work/ni03/linux с исходным KUnit-патчем. Наложить lab/interactive/power03/observe.patch один раз через patch --fuzz=0 -p1 в каталоге linux. Для справки в текущем дереве патч уже наложен.
2. Из work/ni03/src/oriole-safe-a2 выполнить команды ниже. kernel03.sh использует отдельную копию объектов kbuild-reference, монтирует исходники и исходный сертификат только для чтения в bwrap. Применяются те же параметры компилятора и Kbuild. Объекты выводятся в work/ni03/kbuild. Цель virtual требуется только для QEMU. Не подменять ею ядро телефона.
3. desktop/build.sh рассчитан на чистый staging. Для пересборки уже подготовленного staging этот шаг пропустить. integrate.sh добавляет файлы сети, диагностику, GBM и маски ненужных служб. candidate03.sh предназначен для разработки в отдельном рабочем дереве и обновляет пины. Для проверки без изменения пинов применять assemble03.sh, затем package03.sh, как ниже.

~~~bash
cd "$HOME/Apps/LinuxPhone/work/ni03/src/oriole-safe-a2"
i=lab/interactive
bash "$i/kernel03.sh" kbuild
bash "$i/kernel03.sh" virtual
bash "$i/desktop/build.sh"
bash "$i/assemble03.sh" verification
bash "$i/package03.sh" verification
kit=$(head -1 "$HOME/Apps/LinuxPhone/work/ni03/verification/build.log")
python3 -B "$i/release_check.py" "$kit"
bash "$i/test03.sh"
python3 -B "$i/test_launcher03.py"
bash "$i/host03/nettest.sh"
unshare -Urn bash "$i/host03/arm-check.sh"
~~~

Сверить boot.img, nura.sqfs и ядро с опубликованными суммами. Идентичность полной сборки из будущих пакетов Edge не гарантируется. Полный список пакетов в installed.txt. Реальная проверка воспроизводимости выполнена на одном ноутбуке из двух копий объектов NI-02 и дважды из одного подготовленного staging rootfs. Пакет также содержит Git bundle и исходники из зафиксированной ревизии. Старые check02.sh и build02.py относятся только к исходной ветке NI-02.

## Виртуальный стенд

~~~bash
bash lab/interactive/vmdeps.sh
PYTHONPATH=.:lab/interactive python3 -Bu lab/interactive/vmwire03.py newvm "$HOME/Apps/LinuxPhone/outputs/oriole-interactive-03/nura.sqfs"
~~~

Вторая консоль тестового стенда может снять кадр командой python3 lab/interactive/qmp03.py newvm frame и остановить гостя аргументом quit. Этот стенд не подключает USB, сеть, диски Android или пользовательские каталоги к гостю. Служебный init только для VM берёт проверку SHA-256 и переход в systemd из боевого кода. Вместо ACM он использует виртуальный последовательный порт. Он генерирует PIN в памяти, измеряет память и один раз останавливает только гостевой Phoc после 300 с для проверки восстановления. Результат наблюдается через журнал QEMU. Штатный initramfs не содержит этой инъекции. Для ручных тестов разработчика в VM нужен отдельный временный PIN.

Для отдельной имитации двух отказов запустить из oriole-safe-a2

~~~bash
PYTHONPATH=.:lab/interactive python3 -Bu lab/interactive/vmwire03.py doublefail "$HOME/Apps/LinuxPhone/outputs/oriole-interactive-03/nura.sqfs" --fallback
~~~

В этом варианте гость без сети запрашивает графический профиль gpu без Panfrost. Виртуальный наблюдатель начиная с отметки 90 с завершает до двух разных процессов Phoc после получения ready. Проверить в work/ni03/vm/doublefail/serial выбор pixman, смену PID, затем ready=0 fallback=1. VM наблюдает маркер службы, у неё нет физического framebuffer supervisor. Завершить через python3 lab/interactive/qmp03.py doublefail quit.

Для проверки сохранённых локальных журналов двух виртуальных испытаний выполнить из oriole-safe-a2

~~~bash
python3 -B lab/interactive/soak_check03.py "$HOME/Apps/LinuxPhone/work/ni03/vm/failure4" "$HOME/Apps/LinuxPhone/work/ni03/vm/duration4"
~~~

Подставить имена новых прогонов при повторении. Время демонстрации в demo03.py подписано для сборки NI-03. Для нового выпуска обновить цифры по его собственному журналу.
