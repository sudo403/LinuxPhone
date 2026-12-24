static int stats(char *p, size_t size, struct shared *s, unsigned beat) {
  struct live *l = &s->l;
  return snprintf(
      p, size,
      "NURA NI-03 SUP=1 beat=%u uptime_ms=%llu app=%d fps10=%d render_us=%d "
      "frames=%d respawns=%d reason=%d limited=%d "
      "touch=%d keys=%d events=%u contacts=%d dropped=%u errors=%u active=%d "
      "hz=%d x=%d y=%d xmin=%d xmax=%d ymin=%d ymax=%d "
      "battery=%d mV=%d mA=%d dC=%d peak_mC=%d online=%d charging=%d "
      "available_kB=%d total_kB=%d gpu=%d node=%d gpu_MHz=%d usb_bytes=%llu "
      "tx_errors=%u "
      "big=%d mid=%d little=%d g3d=%d isp=%d tpu=%d "
      "cpu=%d,%d,%d,%d,%d,%d,%d,%d MHz=%d,%d,%d,%d,%d,%d,%d,%d "
      "eco=%d cooling=%d gpu_busy=%d backend=%d gpu_state=%d bench=%d "
      "mW=%d avg10=%d avg30=%d avg60=%d fg=%d brid=%d raw=%d aafv=%d "
      "idle=%d,%d,%d,%d,%d,%d,%d,%d\n",
      beat, (unsigned long long)(mono_ns() / 1000000), l->app, l->fps10,
      l->cost, l->frames, l->respawns, l->reason, l->limited, l->touch, l->keys,
      l->events, l->contacts, l->drops, l->errors, l->active, l->rate,
      s->handoff?NA:l->last_x, s->handoff?NA:l->last_y, l->x0, l->x1, l->y0, l->y1, l->battery, l->mv,
      l->ma, l->temp, l->peak, l->online, l->charging, l->avail, l->total,
      l->gpu, l->node, l->gfreq, (unsigned long long)l->bytes, l->tx_errors,
      l->zone[0], l->zone[1], l->zone[2], l->zone[3], l->zone[4], l->zone[5],
      l->load[0], l->load[1], l->load[2], l->load[3], l->load[4], l->load[5],
      l->load[6], l->load[7], l->freq[0], l->freq[1], l->freq[2], l->freq[3],
      l->freq[4], l->freq[5], l->freq[6], l->freq[7], l->g.eco, l->p.cooling,
      l->p.busy, l->g.backend, l->g.state, l->g.bench, l->p.mw, l->p.avg[0],
      l->p.avg[1], l->p.avg[2], l->p.fg[0], l->p.fg[1], l->p.fg[5], l->p.aafv,
      l->p.idle[0], l->p.idle[1], l->p.idle[2], l->p.idle[3], l->p.idle[4],
      l->p.idle[5], l->p.idle[6], l->p.idle[7]);
}
