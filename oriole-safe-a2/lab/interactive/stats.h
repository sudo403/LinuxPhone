static int stats(char *p, size_t size, struct shared *s, unsigned beat) {
  struct live *l = &s->l;
  return snprintf(
      p, size,
      "NURA NI-01 PID=1 beat=%u uptime_ms=%llu app=%d fps10=%d render_us=%d "
      "frames=%d respawns=%d reason=%d limited=%d "
      "touch=%d keys=%d events=%u contacts=%d dropped=%u errors=%u active=%d "
      "hz=%d x=%d y=%d xmin=%d xmax=%d ymin=%d ymax=%d "
      "battery=%d mV=%d mA=%d dC=%d peak_mC=%d online=%d charging=%d "
      "available_kB=%d total_kB=%d gpu=%d node=%d gpu_MHz=%d usb_bytes=%llu "
      "tx_errors=%u "
      "big=%d mid=%d little=%d g3d=%d isp=%d tpu=%d "
      "cpu=%d,%d,%d,%d,%d,%d,%d,%d MHz=%d,%d,%d,%d,%d,%d,%d,%d\n",
      beat, (unsigned long long)(mono_ns() / 1000000), l->app, l->fps10,
      l->cost, l->frames, l->respawns, l->reason, l->limited, l->touch, l->keys,
      l->events, l->contacts, l->drops, l->errors, l->active, l->rate,
      l->last_x, l->last_y, l->x0, l->x1, l->y0, l->y1, l->battery, l->mv,
      l->ma, l->temp, l->peak, l->online, l->charging, l->avail, l->total,
      l->gpu, l->node, l->gfreq, (unsigned long long)l->bytes, l->tx_errors,
      l->zone[0], l->zone[1], l->zone[2], l->zone[3], l->zone[4], l->zone[5],
      l->load[0], l->load[1], l->load[2], l->load[3], l->load[4], l->load[5],
      l->load[6], l->load[7], l->freq[0], l->freq[1], l->freq[2], l->freq[3],
      l->freq[4], l->freq[5], l->freq[6], l->freq[7]);
}
