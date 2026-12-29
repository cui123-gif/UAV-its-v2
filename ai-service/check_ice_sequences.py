"""Secondary stress test on previously unused frames in held-out camera sequences."""
import asyncio
import hashlib
from io import BytesIO
import json
from collections import Counter, defaultdict
from zipfile import ZipFile

from fastapi import UploadFile
import app
from compare_models import DATA
from evaluate_onnx import scores, iou


async def evaluate():
    source = json.loads((DATA.parent/'blackice_yolo/source.json').read_text())
    groups = source['capture_group_splits']
    seen = {r['sha256'] for r in source['records']}
    samples = defaultdict(list)
    for path in sorted(DATA.parent.glob('*_blackice_annotations.json')):
        obj = json.loads(path.read_text())
        truth = defaultdict(list)
        for ann in obj['annotations']:
            if ann['category_id'] == 1:
                truth[ann['image_id']].append(ann['bbox'])
        for im in obj['images']:
            group = groups[im['date_captured']]
            if group == 'train':
                continue
            name = f"OD/{path.name.split('_')[0]}/{im['file_name']}"
            w,h = im['width'], im['height']
            boxes = [[x/w,y/h,a/w,b/h] for x,y,a,b in truth[im['id']]]
            samples[group].append((name,boxes))
    result = {}
    with ZipFile(DATA.parent/'external/OD.zip') as z:
        for group, items in sorted(samples.items()):
            cases = []
            counts = Counter(tp=0,fp=0,fn=0)
            for name, boxes in sorted(items,key=lambda t:hashlib.sha256(t[0].encode()).digest()):
                digest = hashlib.sha256(z.read(name)).hexdigest()
                if digest in seen:
                    continue
                seen.add(digest)
                cases.append((name,boxes))
                if len(cases)==100:
                    break
            for i in range(0,len(cases),4):
                batch = cases[i:i+4]
                files = [UploadFile(file=BytesIO(z.read(name)),filename='frame.jpg') for name,_ in batch]
                rows = (await app.detect_batch(files,conf=None,iou=.45))['results']
                for (_,boxes),dets in zip(batch,rows,strict=True):
                    for row in dets:
                        if row['cls']!='road_ice':
                            continue
                        quality,index = max(((iou(row['bbox'],b),j) for j,b in enumerate(boxes)),default=(0,None))
                        if quality>=.5:
                            boxes.pop(index)
                            counts['tp']+=1
                        else:
                            counts['fp']+=1
                    counts['fn']+=len(boxes)
            result[group] = dict(images=len(cases),counts=counts,**scores(counts))
    return result


if __name__=='__main__':
    print(json.dumps(asyncio.run(evaluate()),indent=2))
