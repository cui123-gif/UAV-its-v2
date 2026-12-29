"""Train a small upsampling head on frozen DINOv2 maps and FloodNet train masks."""
from io import BytesIO
from zipfile import ZipFile
from PIL import Image
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from dino_features import CACHE, DATA, H, W


def head():
    return nn.Sequential(nn.Conv2d(384,64,1),nn.BatchNorm2d(64),nn.GELU(),nn.Dropout2d(.15),
                         nn.Conv2d(64,64,3,padding=1),nn.BatchNorm2d(64),nn.GELU(),
                         nn.Conv2d(64,16,1),nn.PixelShuffle(4))


def features(p):
    return torch.from_numpy(np.load(CACHE/(p.stem+'.npy'))[384:]).float()


def main():
    torch.manual_seed(42)
    torch.set_num_threads(3)
    model = head()
    opt = torch.optim.AdamW(model.parameters(),lr=.002)
    paths = sorted((DATA/'images/train').glob('*FloodNet*'))
    paths += sorted((DATA/'images/train').glob('*'))[::26]
    x = torch.empty(len(paths),384,H,W)
    y = torch.zeros(len(paths),1,H*4,W*4)
    with ZipFile(next(DATA.parent.glob('floodnet-*.zip'))) as z:
        for i,p in enumerate(paths):
            x[i] = features(p)
            if 'FloodNet' in p.name:
                key = p.stem.split('_')[-1]
                mask = Image.open(BytesIO(z.read(f'train/train-label-img/{key}_lab.png')))
                truth = torch.from_numpy((np.asarray(mask)==3).astype('float32'))
                y[i] = F.interpolate(truth[None,None],(H*4,W*4),mode='area')[0]
    print(len(paths),y.mean().item(),flush=True)
    for epoch in range(14):
        model.train()
        for idx in torch.randperm(len(paths)).split(12):
            xx,yy = x[idx],y[idx]
            if torch.rand(1).item()<.5:
                xx,yy = xx.flip(3),yy.flip(3)
            pred = model(xx)
            mask = pred.sigmoid()
            dice = 1-(2*(mask*yy).sum()+1)/(mask.sum()+yy.sum()+1)
            loss = dice+F.binary_cross_entropy_with_logits(pred,yy,pos_weight=torch.tensor(3.))
            opt.zero_grad()
            loss.backward()
            opt.step()
        print(epoch,loss.item(),flush=True)
    torch.save(model.state_dict(),CACHE.parent/'water-head.pt')
    model.eval()
    with torch.no_grad():
        for split in ('valid','test'):
            files = sorted((DATA/'images'/split).glob('*'))
            maps = {}
            for i in range(0,len(files),12):
                batch = files[i:i+12]
                output = model(torch.stack([features(p) for p in batch])).sigmoid()
                for p,pm in zip(batch,output):
                    maps[p.stem] = (pm[0].numpy()*255).astype('uint8')
            np.savez_compressed(CACHE.parent/f'water-{split}.npz',**maps)


if __name__=='__main__':
    main()
