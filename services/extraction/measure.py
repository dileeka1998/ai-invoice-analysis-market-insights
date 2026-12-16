"""App diagnostics. RSS includes all resident models and excludes child OCR processes."""
from contextlib import contextmanager
from pathlib import Path
import sys
from threading import Event, Thread
from time import monotonic


def resident_bytes():
    if sys.platform == 'linux':
        with Path('/proc/self/status').open() as status:
            return int(next(line for line in status if line.startswith('VmRSS:')).split()[1]) * 1024
    import psutil
    return psutil.Process().memory_info().rss


@contextmanager
def measure():
    stop = Event()
    stats = {'peakRssBytes': resident_bytes()}

    def sample():
        while not stop.wait(.05):
            stats['peakRssBytes'] = max(stats['peakRssBytes'], resident_bytes())

    sampler = Thread(target=sample, daemon=True)
    sampler.start()
    start = monotonic()
    try:
        yield stats
    finally:
        stats['elapsedMs'] = round((monotonic() - start) * 1000, 2)
        stop.set()
        sampler.join()
        stats['peakRssBytes'] = max(stats['peakRssBytes'], resident_bytes())
