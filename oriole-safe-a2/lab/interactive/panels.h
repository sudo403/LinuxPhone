static void view02(struct shared *s) {
  struct live *l = &s->l;
  struct graphics02 *g = &l->g;
  struct power02 *p = &l->p;
  int c = 0;
  unsigned hue = tint[u.app];
  if (u.app == 10) {
    for (int i = 0; i < 8; i++) {
      int y = 360 + 207 * i;
      button(i, 54, y, 972, 178, titles[i + 11], tint[i + 11]);
      txt(960, y + 103, -140, 2, DIM, "%02d", i + 1);
    }
    return;
  }
  if (u.app == 11 || u.app == 12) {
    card(350, 570);
    if (lab.cmd != PLAY_GLES && lab.got && lab.app == u.app) {
      for (int y = 0; y < 512; y++)
        for (int x = 0; x < 512; x++)
          canvas[380 + y][284 + x] = lab.preview[(255 - y / 2) * 256 + x / 2];
    } else {
      icon(4, 540, 525, PLUM);
      center(680, 3, FG, u.app == 11 ? "Mali-G78" : "CPU   /   GLES");
      center(795, 1, DIM,
             u.app == 11 ? "Проверка запускается вручную"
                         : "10 сцен    ·    256 × 256");
    }
    card(952, 546);
    const char *states[] = {"Ожидание", "В работе", "Готово",
                            "Отказ",    "SOFTWARE", "Остановлено"};
    row(1041, "Результат", g->state==3&&!permitted(l,RUN_GLES)?blocked03(l):states[g->state], g->state == 3 ? RED : CY);
    row(1132, "Режим",
        g->mode == 2 ? "AUTO"
        : g->mode    ? "HARDWARE"
                     : "SOFTWARE",
        PLUM);
    if (u.app == 11) {
      row(1223, "Panfrost · renderD", l->gpu ? val(l->node, "") : "N/A", SKY);
      row(1314, "Ядра", g->cores ? val(g->cores, "") : "N/A", FG);
      row(1405, "Задания GPU", p->jobs >= 0 ? val((int)p->jobs, "") : "N/A",
          FG);
      button(0, 54, 1530, 972, 155, lab.pid ? "Стоп" : "Проверить GPU",
             lab.pid ? RED : CY);
      button(1, 54, 1710, 972, 155, "Выбрать режим", g->verified ? PLUM : DIM);
      button(2, 54, 1890, 470, 155, "Сравнение", SKY);
      button(3, 556, 1890, 470, 155, "GPU UI · 12 с",
             g->verified && g->mode ? CY : DIM);
    } else {
      for (int i = 0; i < 2; i++)
        row(1223 + 91 * i, i ? "GLES  ·  P95" : "CPU  ·  P95",
            g->count[i] ? val(g->p95[i], " мкс") : "N/A", FG);
      row(1405, "Цель сцены", val(g->target, " FPS"), GOLD);
      button(0, 54, 1530, 470, 155, "CPU", CY);
      button(1, 556, 1530, 470, 155, "GLES",
             g->verified && g->mode ? PLUM : DIM);
      button(2, 54, 1710, 972, 155, "Стоп", RED);
      button(3, 54, 1890, 972, 155, "Цель 30  /  60 FPS", SKY);
    }
    return;
  }
  card(350, 1670);
#define ITEM(a, b) row(465 + 121 * (c++), a, b, hue)
  if (u.app == 13) {
    ITEM("Поток АКБ", p->mw == NA ? "N/A"
                      : p->mw > 0 ? "В батарею"
                      : p->mw < 0 ? "Из батареи"
                                  : "Около нуля");
    ITEM("Сейчас · расчёт", val(p->mw, " мВт"));
    ITEM("За 10 с", val(p->avg[0], " мВт"));
    ITEM("За 30 с", val(p->avg[1], " мВт"));
    ITEM("За 60 с", val(p->avg[2], " мВт"));
    ITEM("Вход · лимит", val(p->input_limit, " мА"));
    ITEM("Цель MSC", val(p->target_mv, " мВ"));
    ITEM("Ток · предел", val(p->target_ma, " мА"));
    char estimate[48] = "N/A";
    int loss = p->loss10;
    if (loss != NA)
      snprintf(estimate, sizeof estimate, "%.1f %% / ч", loss / 10.0);
    ITEM("Оценка разряда", estimate);
    plot(1610, 190, u.watts, GOLD, -4000, 4000);
    txt(96, 1875, 886, 0, DIM, "Знак датчика · без оценки потерь USB");
  } else if (u.app == 14) {
    ITEM("EEPROM", p->fg[0] == 1   ? "Прочитана"
                   : p->fg[0] == 0 ? "Ожидание"
                                   : "N/A");
    ITEM("BRID из EEPROM", p->fg[1] == 2   ? "2 · COS"
                           : p->fg[1] == 3 ? "3 · LSN"
                                           : "N/A");
    ITEM("GMSR", p->fg[6] == 1 ? "Проверен" : p->fg[6] == 0 ? "Ошибка" : "N/A");
    int ready = p->fg[0] == 1;
    ITEM("CNHS", !ready || p->fg[8] != 1 ? "N/A"
                 : p->fg[9] == 1         ? "Переполнение"
                                         : "Без переноса");
    ITEM("Счётчик · raw", val(p->fg[5], ""));
    ITEM("Смещение", val(ready ? p->fg[10] : NA, ""));
    ITEM("Циклы · оценка", val(ready && p->fg[12] == 1 ? p->fg[11] : NA, ""));
    int full = p->full, design = p->design, soc = p->fg[13];
    char health[32] = "N/A", raw[32] = "N/A";
    if (ready && soc >= 0 && soc <= 25600)
      snprintf(raw, sizeof raw, "%.2f %%", soc / 256.0);
    if (design > 0 && full > 0)
      snprintf(health, sizeof health, "%.1f %%", 100.0 * full / design);
    ITEM("RepSOC · старт", raw);
    ITEM("Заряд · сейчас", val(l->battery, " %"));
    ITEM("Полная · FG", val(full, " мАч"));
    ITEM("Проектная", val(design, " мАч"));
    ITEM("Ресурс · оценка", health);
    txt(96, 1940, 868, 0, DIM, "Только чтение. Вычет AAFV %s", val(p->aafv, " мВ"));
  } else if (u.app == 15) {
    const char *n[] = {"Big", "Middle", "Little", "GPU", "ISP", "TPU"};
    for (int i = 0; i < 6; i++) {
      int v = l->zone[i];
      ITEM(n[i], temp(v == NA ? NA : v / 100));
    }
    ITEM("Аккумулятор", temp(l->temp));
    ITEM("Охлаждение", p->cooling == NA ? "N/A"
                       : p->cooling     ? "Активно"
                                        : "Простой");
    ITEM("Ограничение UI", l->limited ? "Да" : "Нет");
    plot(1570, 290, u.heat, GOLD, 0, 500);
    txt(96, 1940, 875, 0, DIM, "История температуры аккумулятора");
  } else if (u.app == 16) {
    for (int i = 0; i < 8; i++) {
      char buf[36];
      snprintf(buf, sizeof buf, "CPU %d · простой", i);
      ITEM(buf, val(p->idle[i], " %"));
    }
    ITEM("GPU · занято", val(p->busy, " %"));
    ITEM("GPU · частота", val(l->gfreq, " МГц"));
    ITEM("Кадр UI", val(l->cost, " мкс"));
    ITEM("Память", l->avail ? val(l->avail / 1024, " МиБ") : "N/A");
  } else if (u.app == 17) {
    ITEM("DRM", s->fb_driver == 2   ? "gs101-drm"
                : s->fb_driver == 1 ? "SimpleDRM"
                                    : "N/A");
    ITEM("Разъёмы", s->kms_connectors < 0 ? "N/A" : val(s->kms_connectors, ""));
    ITEM("Ошибка FB", val(s->screen_error, ""));
    ITEM("Прошлая ошибка", val(g->last_errno, ""));
    ITEM("Panfrost", l->gpu ? "Обнаружен" : "N/A");
    ITEM("GPU fault", g->fault ? "Да" : "Не замечен");
    ITEM("FTS", val(l->touch, " слотов"));
    ITEM("CDC ACM", status(s->usb[9]));
    ITEM("Ошибки USB", val(l->tx_errors, ""));
    ITEM("PM Sleep", "Отключён");
    ITEM("UFS", "Исключён");
  } else {
    ITEM("Экран", "1080 × 2400");
    ITEM("Запрошено", "60 Гц");
    ITEM("Яркость панели", "Без записи");
    ITEM("Сон ОС", "Выключен");
    ITEM("Отрисовка", g->eco ? "Эко" : "Активная");
    ITEM("Вывод", "fbdev");
    ITEM("Яркость UI", u.dim == 1 ? "70 %" : u.dim == 2 ? "40 %" : "100 %");
    button(0, 94, 1510, 884, 172, "Затемнение UI", CY);
    button(1, 94, 1750, 884, 172,
           u.still ? "Включить анимации" : "Отключить анимации", PLUM);
  }
#undef ITEM
}
