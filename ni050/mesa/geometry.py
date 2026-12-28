"""Сопоставить снимки QEMU 720×1600. Файлы не изменяются."""
from pathlib import Path
import json
import sys
from PIL import Image, ImageChops


def compare(desktop, reference, sample):
    if any(img.size!=(720,1600) for img in (desktop, reference, sample)):
        raise ValueError('Нужны три снимка Virtual-1 разрешением 720×1600')
    # Compare the entire row up to the 30-pixel bottom navigation area.
    diff = ImageChops.difference(desktop, sample).crop((0,0,720,1570)).getbbox()
    edge = diff[3] if diff else 0
    # Identical scale, same Settings page. Skip the top bar and thumbnail loading.
    target = sample.crop((0,206,720,900))
    scores = {}
    for shift in range(97):
        baseline = reference.crop((0,206+shift,720,900+shift))
        counts = ImageChops.difference(baseline, target).histogram()
        scores[shift] = 720*694*3 - sum(counts[::256])
    best = min(scores, key=scores.get)
    return dict(bottom_wallpaper_rows=1570-edge, start_y=edge,
                upward_shift_px=best, nonmatching_channels=scores[best],
                nonmatching_without_shift=scores[0])


def bottom_rows(directory, prefix):
    def read(png):
        img = Image.open(png).convert('RGB')
        if img.size != (720, 1600):
            raise ValueError('Unexpected virtual output')
        return img.crop((0,0,720,1570))
    desktop = read(directory/(prefix+'.png'))
    result = {}
    for sample in sorted(directory.glob(prefix+'-*.png')):
        bounds = ImageChops.difference(desktop, read(sample)).getbbox()
        # A capture identical to the desktop has no evidence of an app.
        result[sample.stem[len(prefix)+1:]] = 1570-bounds[3] if bounds else None
    return result


if __name__=='__main__' and len(sys.argv)==3:
    print(json.dumps(dict(ni050=bottom_rows(Path(sys.argv[1]),'final-boot1'),
                          ni051=bottom_rows(Path(sys.argv[2]),'boot1')),indent=2))
elif __name__=='__main__':
    directory=Path(sys.argv[1])
    names=('final-boot1.png','boot1-settings.png','final-boot1-settings.png')
    print(json.dumps(compare(*(Image.open(directory/p).convert('RGB') for p in names)), indent=2))
