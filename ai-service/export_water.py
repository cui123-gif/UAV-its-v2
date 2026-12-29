"""Export the frozen encoder and the trained pixel head as one CPU-compatible ONNX."""
import torch
from torch import nn
from dino_features import Backbone, CACHE, H, W
from train_water import head


class FloodedRoad(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = Backbone()
        self.head = head()
        self.head.load_state_dict(torch.load(CACHE.parent/'water-head.pt',map_location='cpu'))

    def forward(self, rgb):
        return self.head(self.encoder(rgb)[:,384:]).sigmoid()


if __name__=='__main__':
    torch.set_num_threads(3)
    torch.onnx.export(FloodedRoad().eval(),torch.zeros(1,3,H*14,W*14),
                      str(CACHE.parent/'water.onnx'),opset_version=15,
                      input_names=['rgb'],output_names=['probability'])
