"""Download immutable training inputs and prepare extra train-only examples."""
from pathlib import Path
from collections import defaultdict
import hashlib
import json
import re
import zipfile
import requests
import numpy as np
from PIL import Image
from io import BytesIO
import prepare_floodnet_subset as flood

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'training_data/road_inspection_multi_ice'
EXT = ROOT/'training_data/external'
ASSETS = {
    'road11.onnx': ('https://huggingface.co/SawantTej/road-damage-yolo/resolve/main/yolo11n_800.onnx',
                    '17a8c8bb373662516ee36a04f8a75208f36031e8069b10a4141fef132d741478'),
    'road26.onnx': ('https://huggingface.co/SawantTej/road-damage-yolo/resolve/main/yolo26n_640.onnx',
                    'c6fc6bc3ef975222b0ff776ec6d13ceb9892e45bb0d86d41c457f55d73084506'),
    'india.zip': ('https://huggingface.co/datasets/aiswarya9302/RDD_2022India/resolve/main/RDD2022_India.zip',
                  'dc78c7203aa5631c5b6a9ebcee0b0009d545a0664064692df77bbb86d54dfab3'),
    'OD.zip': ('https://zenodo.org/api/records/10428765/files/OD.zip/content',
               '993a2cc4585836719548dbf5938baa9ae5dbccd57f659c2d828516e5f838252a'),
    'din.safetensors': ('https://huggingface.co/facebook/dinov2-small/resolve/main/model.safetensors',
                        'ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1'),
    'yolo26n.pt': ('https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt',
                   '9b09cc8bf347f0fc8a5f7657480587f25db09b34bf33b0652110fb03a8ad4fef')
}


def fetch(name):
    url, expected = ASSETS[name]
    path = EXT/name
    EXT.mkdir(exist_ok=True)
    temp = path.with_suffix('.download')
    if not path.exists():
        with requests.get(url,stream=True,timeout=180) as r, temp.open('wb') as f:
            r.raise_for_status()
            for chunk in r.iter_content(1024*256):
                f.write(chunk)
    candidate = path if path.exists() else temp
    if hashlib.sha256(candidate.read_bytes()).hexdigest() != expected:
        raise ValueError(f'Unexpected digest for {name}')
    if candidate == temp:
        temp.replace(path)
    return path


def prepare():
    for name in ASSETS:
        fetch(name)
    for k in ['images','labels']:
        (EXT/k/'train').mkdir(parents=True,exist_ok=True)
    seen = set()
    old = set()
    for p in (DATA/'images').glob('*/*'):
        digest = hashlib.sha256(p.read_bytes()).digest()
        if digest in seen:
            raise ValueError(f'Duplicate source image {p}')
        seen.add(digest)
        old.add(p.stem.split('_',2)[-1])
    rows = []

    def add(stem,data,labels):
        digest = hashlib.sha256(data).digest()
        if stem in old or digest in seen or not labels:
            return False
        seen.add(digest)
        assert re.fullmatch(r'[A-Za-z0-9_]+',stem)
        (EXT/'images/train'/f'{stem}.jpg').write_bytes(data)
        (EXT/'labels/train'/f'{stem}.txt').write_text(labels)
        rows.append(stem)
        return True

    with zipfile.ZipFile(EXT/'india.zip') as z:
        assert b'2: D20_alligator_crack' in z.read('data.yaml')
        for name in sorted(z.namelist()):
            if not re.fullmatch(r'train/labels/India_[0-9]+.txt',name):
                continue
            labels = z.read(name).decode()
            if any(line.startswith('2 ') for line in labels.splitlines()):
                add(Path(name).stem,z.read(name.replace('/labels/','/images/').replace('.txt','.jpg')),labels)
    print('India D20',len(rows),flush=True)
    groups = json.loads((DATA.parent/'blackice_yolo/source.json').read_text())['capture_group_splits']
    with zipfile.ZipFile(EXT/'OD.zip') as z:
        for path in sorted(DATA.parent.glob('*_blackice_annotations.json')):
            split = path.name.split('_')[0]
            obj = json.loads(path.read_text())
            boxes = defaultdict(list)
            for a in obj['annotations']:
                if a['category_id']==1:
                    boxes[a['image_id']].append(a['bbox'])
            for im in obj['images']:
                dt = im['date_captured']
                if groups[dt]!='train':
                    continue
                fname = im['file_name']
                frame = int(re.match(r'image_(\d+)',fname)[1])
                if frame%2:
                    continue
                stem = 'OD_'+dt[11:19].replace(':','')+f'_{frame:04d}'
                w,h = im['width'],im['height']
                labels = ''
                for x,y,bw,bh in boxes[im['id']]:
                    a,b = max(0,x),max(0,y)
                    c,d = min(w,x+bw),min(h,y+bh)
                    if c>a and d>b:
                        labels += f'6 {(a+c)/2/w} {(b+d)/2/h} {(c-a)/w} {(d-b)/h}\n'
                add(stem,z.read(f'OD/{split}/{fname}'),labels)
    print('extra ice',sum(k.startswith('OD') for k in rows),flush=True)
    with zipfile.ZipFile(next(DATA.parent.glob('floodnet-*.zip'))) as z:
        for path in sorted(z.namelist()):
            match = re.fullmatch(r'train/train-label-img/(\d+)_lab.png',path)
            if not match:
                continue
            num = match[1]
            boxes = flood.flood_boxes(np.asarray(Image.open(BytesIO(z.read(path)))))
            if boxes:
                add('FloodNet_'+num,z.read(f'train/train-org-img/{num}.jpg'),
                    ''.join('4 '+' '.join(map(str,b))+'\n' for b in boxes))
    print('extra flood',sum(k.startswith('FloodNet') for k in rows))
    (EXT/'manifest.json').write_text(json.dumps(rows,indent=2))


if __name__=='__main__':
    prepare()
