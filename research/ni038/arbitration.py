"""Virtual ceiling calculation only. There is deliberately no write method."""
STOCK = (1803, 2253, 2802)
NORMAL = (1803, 1999, 1745)
SAVER = (1328, 1491, 1277)
FLOOR = (738, 799, 500)


def plan(profile, safety, thermal, external, *, qualified=False, healthy=True, owners=1):
    caps = [safety, thermal, external]
    if owners != 1 or not healthy or any(not isinstance(c, (tuple, list)) or len(c) != 3
            or any(type(x) is not int or x <= 0 for x in c) for c in caps):
        return dict(state='abort', ceiling=None)
    # Contract: safety and thermal are separate kernel votes. The optional
    # profile owner may only add a stricter request. Never release on PPD loss.
    vote = {'balanced': STOCK, 'power-saver': SAVER, 'performance': STOCK}.get(profile)
    if vote is None:
        return dict(state='freeze', ceiling=None)
    bounds = [STOCK if qualified else NORMAL, vote, *caps]
    return dict(state='model', ceiling=tuple(map(min, zip(*bounds))),
                preference={'balanced': 'default', 'performance': 'latency',
                            'power-saver': 'energy'}[profile])


class Readback:
    """One request generation per policy, MHz and monotonic microseconds."""
    def __init__(self):
        self.generation = self.seen = -1
        self.pending = None
        self.fault = False

    def fail(self):
        self.fault = True
        return 'abort'

    def request(self, generation, at, maximum):
        if (self.fault or generation <= self.generation or at < self.seen or
                (self.pending is not None and maximum >= self.pending[1]) or maximum <= 0):
            return self.fail()
        self.generation, self.seen, self.pending = generation, at, (at, maximum)
        self.confirmed = False
        return 'pending'

    def tick(self, at):
        if self.fault or at < self.seen or (self.pending and at-self.pending[0] >= 1_000_000):
            return self.fail()
        self.seen = at
        return 'pending' if self.pending else 'idle'

    def observe(self, generation, at, actual, governor='schedutil'):
        if self.fault or generation > self.generation or self.generation < 0:
            return self.fail()
        if generation < self.generation:
            return 'obsolete'
        if at < self.seen or governor != 'schedutil' or actual <= 0:
            return self.fail()
        self.seen = at
        if self.pending:
            start, self.target = self.pending
            if at-start > 1_000_000:
                return self.fail()
        if actual > self.target:
            if self.confirmed or at-start >= 1_000_000:
                return self.fail()
            return 'pending'
        self.pending, self.confirmed = None, True
        return 'external' if actual < self.target else 'confirmed'


class ProfileBridge:
    """D-Bus property client model. Preserve the stricter vote across restarts."""
    def __init__(self):
        self.vote = NORMAL
        self.ready = False

    def change(self, active, safety, cooling, qos, *, validated=False, **health):
        result = plan(active, safety, cooling, qos, **health)
        if result['state'] != 'model':
            self.ready = False
        if result['state'] == 'abort':
            return result
        limit = result.get('ceiling') or tuple(map(min, zip(safety, cooling, qos, NORMAL)))
        self.ready = result['state']=='model' and (self.ready or validated)
        if not self.ready:
            limit = tuple(map(min, zip(limit, self.vote)))
        self.vote = limit
        return dict(result, ceiling=limit, revalidate=not self.ready)
