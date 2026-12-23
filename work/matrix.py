import os,re
from pathlib import Path
base=Path(os.environ['P'])
out=['# Матрица устранения рисков','',
'Номера A и R — строки исходных AUDIT_REPORT.md и RISK_REPORT.md из набора evidence/input-reports.sha256. Ссылки относятся к текущему форку. FIXED относится только к названной локальной ошибке. MITIGATED означает частичное снижение риска, ISOLATED обозначает исключённый путь, BLOCKED требует новых доказательств. Тексты исходных операций служат идентификаторами и не предназначены для запуска.','',
'В таблице K обозначает components/pmaports-oriole/device/linux-postmarketos-gs101. Номер патча в K указывает его префикс. T обозначает tests/test_ с расширением .py.','',
'|Источник и проблема|Статус|Файл и коммит|Проверка|Остаток|','|---|---|---|---|---|']
rules={
'usb':('BLOCKED','safe/installer.py 58f8bd9c','T installer, faults','Нужен исправный USB и контроль питания.'),
'b':('BLOCKED','safe/installer.py 58f8bd9c','T installer','Нет чтения ARB и независимой версии B.'),
'ota':('BLOCKED','safe/recovery.py e72fcf81','T installer, recovery','Нельзя доказать завершение merge или независимость super.'),
'data':('BLOCKED','safe/backup.py 395baeae','T backup','Нет доступа до первого старта, нет копии ключей и eSIM.'),
'raw':('ISOLATED','scripts/slot-fastboot.sh 24dc6531','T retired, faults','Внешний инструмент или загрузчик может менять состояние.'),
'lock':('ISOLATED','safe/installer.py 58f8bd9c','T installer','Смена блокировки вне программы угрожает данным.'),
'stock':('MITIGATED','safe/recovery.py e72fcf81','T recovery, evidence/validation.json','Проверены данные ZIP, конкретный путь восстановления не подтверждён.'),
'chain':('ISOLATED','safe/recovery.py e72fcf81','T recovery, installer','Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.'),
'early':('ISOLATED','safe/installer.py 58f8bd9c','T installer, evidence/zip.log','Нет записи. Повреждение ранних разделов может быть необратимым.'),
'images':('MITIGATED','safe/compare.py 67edfc15','T parts','Совпадение интерфейсов не доказывает работу на A2.'),
'extract':('FIXED','components/oriole-android-parts/oriole_android_parts/factory.py 67edfc15','T parts, apks','Извлечение подтверждено, запуск не проверен.'),
'prep':('MITIGATED','safe/prepare.py d13fb2e3','T profiles','Нет полного транзитивного замка зависимостей и rootfs.'),
'helper':('FIXED','components/oriole-android-parts/oriole_android_parts/cli.py ddd007fa, c490d04a','T parts, apks','URL и неверный хеш отвергаются. Закрытый код всё ещё недоверенный.'),
'third':('ISOLATED','evidence/prebuilt.tsv c490d04a','T parts, apks','Не воспроизведены 15 ELF из исходников.'),
'avb':('ISOLATED','safe/installer.py 58f8bd9c','T installer, parts','Подписи кандидата Linux отсутствуют.'),
'slot':('MITIGATED','safe/installer.py 58f8bd9c','T installer','Текущий слот не подтверждает здоровье B.'),
'pair':('MITIGATED','safe/transaction.py 5c92a6a0','T faults','Только память. Нет атомарной пары, физического readback и подтверждения старта.'),
'backup':('MITIGATED','safe/backup.py 29566ce7, 395baeae','T backup','Два чтения и хеши не заменяют согласованный снимок до разблокировки.'),
'cam':('ISOLATED','safe/prepare.py d13fb2e3','T profiles, apks','Нужны проверка OIS и валидатор калибровки.'),
'update':('ISOLATED','components/oriole-system/src/oriole-upgrade 24dc6531','T retired, profiles','Безопасное обновление rootfs и откат пакетов пока отсутствуют.'),
'modem':('ISOLATED','safe/prepare.py d13fb2e3','T profiles, apks','Не подтверждены EFS, выбор modem и взаимодействие RIL.'),
'cal':('ISOLATED','profiles/development.json 9db76e62','T profiles, isolation','Потребуются безопасные чтения persist и выделение AoC.'),
'fp':('ISOLATED','components/oriole-fingerprint/src/storage.py 3497bb68, 662cb539','T isolation, test_storage.py','Нет доказательства корректности Trusty и RPMB.'),
'fde':('ISOLATED','components/oriole-fde/src/weaver.h c2cb7e9f','T luks','Titan закрыт. Не реализована разблокировка корня.'),
'crypto':('MITIGATED','safe/luks.py c2cb7e9f','T luks','Проверен только новый файл. Нет миграции и восстановления на телефоне.'),
'ufs':('MITIGATED','K/0001 f5ee18f9','T kernel, evidence/kernel-development.log','Закрыт sysfs. Действия загрузчика остаются неизвестными.'),
'ee':('MITIGATED','K/0001 f5ee18f9, bb49a970','T kernel, profiles','Путь драйвера закрыт. Физические транзакции не измерены.'),
'ram':('BLOCKED','profiles/init a3b0f2b3','T ramdisk, kernel','Изолированный архив не подтверждает RAM-старт без записей.'),
'lab':('ISOLATED','historical/scripts 24dc6531, ba4e7212','T retired','Вручную переданный интерпретатору архивный файл всё ещё опасен.'),
'policy':('FIXED','components/oriole-gnss/src/gnss-oriole-start 3497bb68','T isolation','Автозагрузка dummy.pol устранена. Нет рабочей политики HAL.'),
'hard':('MITIGATED','profiles/hardened.json d13fb2e3','T profiles, evidence/configs.log','Окончательная политика, подписи модулей и права не аттестованы.'),
'regs':('MITIGATED','profiles/soc.APKBUILD de84b376, K/0002 94608832','T profiles, kernel','Прямой хук снят. MMIO драйверов и терморежим требуют стенда.'),
'net':('MITIGATED','components/oriole-system/Makefile de84b376','T profiles, isolation','Нет автозапуска в локальном пакете. Не проверен сетевой трафик всей ОС.'),
'full':('BLOCKED','safe/kernel_check.py 7a0e68e8','evidence/kernel-development.log','Полная компоновка, пакеты и аппаратные испытания отсутствуют.')}
def row(loc,title,code):
 status,file,test,risk=rules[code]
 out.append(f'|{loc} · {title}|{status}|{file}|{test}|{risk}|')
for item in [
('3, 19–24','locked A, состояние B и откат','b'),('22–23','общие разделы и COW','ota'),('24, 78','контакт USB','usb'),('28–32','ветки, версии и доверие к пакетам','prep'),('32, 36','нет проверенного чистого старта','full'),('36, 40','требование A1 и сравнение загрузчика','images'),('41','вложенный план и system_other','stock'),('42, 46','флаги верхнего vbmeta','avb'),('43','различия разделов','images'),('44','отказ в распознавании A2','extract'),('52','обе цепочки и прямой devinfo','raw'),('52','подтверждение, fallback и смешанная пара','pair'),('52','bBootLunEn','ufs'),('53','Goodix, mfg_data, persist, RPMB','fp'),('54','PTY и несвоевременная копия','backup'),('54','rootfs и PIN','crypto'),('54','модемные шаблоны','modem'),('54','Weaver','fde'),('55','глобальная политика GNSS и FP','policy'),('56','DECON, PCIe, питание, часы, камеры','regs'),('56','запись состояния батареи','ee'),('57','тестовые перезапуски и EUB','lab'),('58','ядро и права','hard'),('59','пароль в SSH, обёртки и lax','lab'),('63','сетевые рецепты и остатки старого дерева','prep'),('64','произвольный URL и предупреждение о хеше','helper'),('65','LTO, SUPL, время и Wi-Fi','net'),('66','сторонние помощники','third'),('67','неизученное поведение и трафик','net'),('71–73','границы статического анализа','full'),('77','утрата данных владельца','data'),('78','место и вторая копия','full'),('79','OEM и B','b'),('79','незавершённое OTA','ota'),('80','нет допуска к запуску','full')]:row('A'+item[0],*item[1:])
for i,(title,k) in enumerate([('обрыв USB','usb'),('ARB','b'),('Virtual A/B','ota'),('уникальные данные','data'),('утрата Fastboot','raw')],6):row('R'+str(i),title,k)
lines=(base/'RISK_REPORT.md').read_text().splitlines()
for start,end,codes in [(18,48,'images lock stock early lock third prep avb slot avb chain ota pair pair chain backup cam prep update early early stock chain avb avb avb chain pair pair slot stock'),(56,78,'stock early early early early ota chain chain chain chain avb avb avb chain ota ota ota ota ota ota ota data data'),(88,101,'raw pair raw ufs update modem cal fp fde ee lab raw raw crypto')]:
 assert len(codes.split())==end-start+1
 for n,code in enumerate(codes.split(),start):
    title=lines[n-1].split('|')[1].replace('Там же','kernel-update')
    row('R'+str(n),title,code)
row('R80','продолжение скрипта после ошибки','stock')
row('R105','зависимость от привилегированного чтения','backup')
row('R107','временный старт после прежних изменений','ram')
Path('RISK_MATRIX.md').write_text('\n'.join(out)+'\n')
