"""Frozen DINOv2-S/14 patch features for road surface segmentation experiments."""
import hashlib
from pathlib import Path
import cv2
import torch
from torch import nn
import torch.nn.functional as F
from safetensors.torch import load_file
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'training_data/road_inspection_multi_ice'
EXT = ROOT / 'training_data/external'
CACHE = ROOT / 'tmp/dinofeatures'
H, W = 24, 32


class Backbone(nn.Module):
    def __init__(self):
        super().__init__()
        path = EXT / 'din.safetensors'
        if hashlib.sha256(path.read_bytes()).hexdigest() != 'ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1':
            raise ValueError('Unexpected facebook/dinov2-small revision')
        self.params = nn.ParameterDict({k.replace('.', '_'):nn.Parameter(v, requires_grad=False)
                                        for k,v in load_file(path).items()})
        self.register_buffer('mean', torch.tensor([.485,.456,.406]).view(1,3,1,1))
        self.register_buffer('std', torch.tensor([.229,.224,.225]).view(1,3,1,1))

    def forward(self, rgb):
        get = lambda key: self.params[key.replace('.', '_')]
        args = lambda key: (get(key+'.weight'),get(key+'.bias'))
        x = F.conv2d((rgb/255-self.mean)/self.std,*args('embeddings.patch_embeddings.projection'),stride=14)
        x = torch.cat([get('embeddings.cls_token').expand(x.size(0),-1,-1), x.flatten(2).transpose(1,2)],1)
        pos = get('embeddings.position_embeddings')
        grid = pos[:,1:].transpose(1,2).reshape(1,384,37,37)
        pos2 = F.interpolate(grid.float(),(H,W),mode='bicubic',align_corners=False).to(x.dtype)
        x = x + torch.cat([pos[:,:1],pos2.flatten(2).transpose(1,2)],1)
        features = []
        for i in range(12):
            prefix = f'encoder.layer.{i}.'
            norm = lambda y,k:F.layer_norm(y,(384,),*args(prefix+k),eps=1e-6)
            fc = lambda y,k:F.linear(y,*args(prefix+k))
            z = norm(x,'norm1')
            q,k,v = [fc(z,'attention.attention.'+s).reshape(x.size(0),-1,6,64).transpose(1,2)
                     for s in ('query','key','value')]
            z = ((q @ k.transpose(-1,-2) / 8).softmax(-1) @ v).transpose(1,2).reshape(x.size(0),-1,384)
            x = x + fc(z,'attention.output.dense')*get(prefix+'layer_scale1.lambda1')
            z = fc(F.gelu(fc(norm(x,'norm2'),'mlp.fc1')),'mlp.fc2')
            x = x + z*get(prefix+'layer_scale2.lambda1')
            if i in (7,11):
                features.append(F.layer_norm(x[:,1:],(384,),eps=1e-6))
        return torch.cat(features,2).transpose(1,2).reshape(x.size(0),768,H,W)


@torch.no_grad()
def extract():
    net = Backbone().cuda().half().eval()
    CACHE.mkdir(exist_ok=True)
    paths = sorted((DATA/'images').glob('*/*'),key=lambda p:'FloodNet' not in p.name and '_OD_' not in p.name)
    paths = [p for p in paths if not (CACHE/(p.stem+'.npy')).exists()]
    for i in range(0,len(paths),8):
        batch = paths[i:i+8]
        images = np.stack([cv2.resize(cv2.imread(str(p)),(W*14,H*14),interpolation=cv2.INTER_AREA)[:,:,::-1] for p in batch])
        values = net(torch.from_numpy(images).permute(0,3,1,2).cuda().half()).cpu().numpy()
        assert np.isfinite(values).all()
        for p,value in zip(batch,values):
            np.save(CACHE/(p.stem+'.npy'),value)
        if i%200==0:
            print(i,len(paths),flush=True)


if __name__=='__main__':
    extract()

