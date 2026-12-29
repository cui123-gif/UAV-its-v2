"""Two controlled external-data trials. Train images only; validation selects checkpoints."""
import argparse
import hashlib
import json
import yaml
import torch
from ultralytics import YOLO
from external_data import DATA, EXT, fetch

RUNS = DATA.parent/'runs'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--ice',action='store_true')
    parser.add_argument('--name',required=True)
    parser.add_argument('--epochs',type=int,default=5)
    args = parser.parse_args()
    out = RUNS/args.name
    out.mkdir(exist_ok=False)
    config = yaml.safe_load((DATA/'data.yaml').read_text())
    extra = json.loads((EXT/'manifest.json').read_text())
    train = []
    for name in extra:
        if args.ice and not name.startswith('OD_'):
            continue
        if name.startswith('India_') and int(name.split('_')[1])%4:
            continue
        train.append(EXT/'images/train'/f'{name}.jpg')
    for p in sorted((DATA/'images/train').glob('*')):
        labels = (DATA/'labels/train'/(p.stem+'.txt')).read_text()
        ids = {int(l.split()[0]) for l in labels.splitlines() if l}
        if args.ice:
            if 6 in ids or int(p.stem.split('_')[1])%35==0:
                train.append(p)
        elif ids.intersection({2,4,6}) or int(p.stem.split('_')[1])%5==0:
            train.extend([p]*(3 if 2 in ids else 1))
    held = {hashlib.sha256(p.read_bytes()).digest() for s in ('valid','test') for p in (DATA/'images'/s).glob('*')}
    if any(hashlib.sha256(p.read_bytes()).digest() in held for p in set(train)):
        raise ValueError('Holdout leaked into training')
    print('train',len(train),'unique',len(set(train)),flush=True)
    (out/'train.txt').write_text('\n'.join(map(str,train)))
    config.update(path=str(DATA),train=str(out/'train.txt'))
    if args.ice:
        val = [str(p) for p in sorted((DATA/'images/valid').glob('*'))
               if '_OD_' in p.name or int(p.stem.split('_')[1])%15==0]
        (out/'val.txt').write_text('\n'.join(val))
        config.update(val=str(out/'val.txt'))
    (out/'data.yaml').write_text(yaml.safe_dump(config))
    torch.backends.cudnn.enabled = False
    model = YOLO(str(fetch('yolo26n.pt') if args.ice else RUNS/'minority_v4/weights/best.pt'))
    size = 320 if args.ice else 416
    model.train(data=str(out/'data.yaml'),epochs=args.epochs,imgsz=size,batch=4,device=0,workers=0,
                seed=42,amp=False,freeze=8,project=str(RUNS),name=args.name,exist_ok=True,
                optimizer='AdamW',lr0=.001 if args.ice else .0004,lrf=.2,warmup_epochs=0,
                scale=.38,translate=.12,degrees=5,flipud=.25,hsv_v=.4,mosaic=0,plots=False,verbose=False)
    model = YOLO(str(out/'weights/best.pt'))
    model.export(format='onnx',imgsz=size,simplify=False,dynamic=True,end2end=False)


if __name__=='__main__':
    main()
