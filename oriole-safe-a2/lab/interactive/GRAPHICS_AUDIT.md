# Графический тракт NI-03.2

Ревизия NI-03.1 dc4b65b, журналы ni.i9jev0qs, список пакетов installed.txt. Данные о версиях относятся к загружаемому образу. Отрисовку каждого клиента в том запуске не трассировали.

| Участок | Установлено | Путь и ограничение |
|---|---|---|
| Клиенты | GTK 3.24.52, GTK 4.24.2, libadwaita 1.10, Console 51.0, Firefox 162.0.1 | GTK3 Cairo, GTK4 запрошен Cairo, Wayland. Firefox рисует Gecko и WebRender, его фактический backend проверяется через about:support. Версию GTK нельзя использовать для вывода о renderer Firefox. |
| Оболочка | Phosh 99990.59.0-r3, Squeekboard 1.43.1, libinput 1.33.1 | Клиенты Wayland. Phosh, экран блокировки и клавиатура используют layer-shell. libinput читает evdev внутри композитора. |
| Композитор | Phoc 0.59.0 со встроенным wlroots (wrap 0.20.2 с изменениями Phoc), Pixman 0.46.4 | DRM backend, программная композиция либо GLES. GTK-параметры не выбирают renderer wlroots. |
| Рендеринг | libdrm 2.4.134, Mesa 26.3.2, EGL/GBM, GLES | Системная Mesa для клиентов. Только проба и Phoc получают локальную GBM-сборку Gallium из /opt/ni03-gbm. |
| Ядро | Linux 7.3.10 с патчами проекта | 1c500000.gpu Panfrost 1.7 зарегистрирован minor 0, gs101-drm minor 1 в NI-03.1. DPU/DECON передаёт буфер через DPP и DSI на OLED. Номер card не фиксируется. |

## Устройства и окружение

Сервис nura-desktop запускается от lab под logind. nura-session очищает LIBGL_ALWAYS_SOFTWARE, WLR_RENDERER, WLR_DRM_DEVICES, WLR_RENDER_DRM_DEVICE, WLR_RENDERER_FORCE_SOFTWARE, GALLIUM_DRIVER, MESA_LOADER_DRIVER_OVERRIDE, EGL_PLATFORM, GSK_RENDERER и пути загрузчика. Для вывода выбирается card с DSI-1, для GLES отдельно доступный renderD* драйвера panfrost после пробы. lab входит в render. WLR_RENDERER=gles2 без LIBGL_ALWAYS_SOFTWARE только у композитора, для резерва pixman. nura-shell удаляет пути GBM и параметры DRM, приложения остаются программными. Для новых профилей GDK_DISABLE=vulkan и фильтр VK_LOADER_DRIVERS_DISABLE исключают попытки PanVK через стандартный загрузчик. Наличие Vulkan ICD на диске ничего не говорит об успешном запуске. В offline сохраняется выбор ПО NI-03.1, включая отдельные настройки клиентов. Профиль не побайтовая копия.

## Буферы и синхронизация

В ветке Pixman wl_shm клиента читается CPU, смешивание и масштабирование выполняет композитор. Возможны преобразования альфы, порядка каналов и дополнительные копии. В GLES wl_shm нужно загружать в текстуру. Для DMA-BUF важны общий формат, stride, layout, совместимость отображения в DMA и синхронизация. Локальные исходники drivers/gpu/drm/gs101/gs101_drm_drv.c и gs101_decon.c ограничивают путь первичной плоскостью XRGB8888/ARGB8888 и непрерывным адресным диапазоном для 32-битного DMA. Запрошен линейный путь без явных modifiers (WLR_DRM_NO_MODIFIERS и WLR_EGL_NO_MODIFIERS). Не доказана поддержка AFBC, нескольких аппаратных плоскостей, KMSRO, direct scanout или zero-copy. Успех собственного импорта GBM не гарантирует импорта в DPU. Счётчики PRIME, fourcc и признак ненулевого modifier относятся только к перехваченным вызовам libdrm. При неявной раскладке отсутствие явного modifier не доказывает LINEAR.

Запрошено 1080×2400 при 60 Гц, масштаб 2,5. Физический период и возможные пропуски не измерены. В DECON flip_bei_start, событие начала и резервный таймер не дают точных оптических времён. Существующие fences и ожидания ядра не менялись, тип синхронизации каждого буфера и доля копирования пока неизвестны. Путь submit → callback включает очередь и обработку события. Отдельного точного времени vblank нет. В QEMU работает virtio-gpu с другим тактированием.

## Источники

[DRM/KMS](https://cdn.kernel.org/doc/html/latest/gpu/drm-kms.html), [выбор renderer wlroots, соседний релиз 0.20.0](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/0.20.0/render/wlr_renderer.c), [дерево Phoc](https://gitlab.gnome.org/World/Phosh/phoc/-/tree/v0.59.0), локальные исходники work/ni03/linux и патчи комплекта. Окончательный тест требует данных именно с DSI и G78.
