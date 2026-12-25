# GPU и доставка

A–F PASS по полученным records; G INCOMPLETE; H NOT OBSERVED.
G0–G12 имеют code0/mismatches0. Первый кадр 48/64, второй 0/64;
invalid_packets0/conflicts[]. Это частичный успех, а не FAIL на конкретном draw.
Records, H trace, startup samples и кадры создаются и доставляются асинхронно.
Последний доставленный G12 не доказывает падение на G12/G13 или конкретном блоке.

wire33: сначала trace, затем готовые records, затем доступные frame blocks,
bounded replay. Один stream удерживает pos/len при short/EAGAIN; новый record
не вставляется внутрь незавершённого. Старый N32 flight мог предшествовать G33.
В NI-03.5.1 C351/L351 идут раньше истории/кадров/kmsg; текущую частичную строку
ради приоритета не обрывают. Возможность доставки при полностью потерянном USB
не гарантируется и не задерживает возврат: grace остаётся 250 мс.

Проверены настоящие packet33/send33/pump через PTY, потеря/позднее подключение,
backpressure без reader, CRC/conflict/torn records и одновременно N32/G33.
Отдельно 60 секунд работают реальные watch35/observe341/ACM на RAM fixtures.
Это не эмуляция физического GPU. Mesa/Panfrost, Phoc/Phosh и nura-probe оставлены
побайтно равными физически проверенной версии.
