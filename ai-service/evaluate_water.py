"""Validation-only tuning of segmentation components for flooded roads."""
from road_water import components
import json
import numpy as np
from compare_models import CACHE
from select_profile import ranked, best, measure, scores


def cache(split,cut,area,maps):
    images = {stem:components(p,cut,area) for stem,p in maps.items()}
    key = f'water{cut}_{area}'
    (CACHE/f'{key}-{split}.json').write_text(json.dumps(dict(images=images)))
    return key


if __name__=='__main__':
    maps = dict(np.load(CACHE.parent/'water-valid.npz'))
    candidates = []
    for cut in (64,96,128,160,192):
        for area in (5,15,30):
            key = cache('valid',cut,area,maps)
            for models in [(key,),('minority_v4_448',key)]:
                data = ranked(models,'valid')[4]
                t,m = best(data)
                candidates.append((m['f1'],cut,area,models,t))
    for result in sorted(candidates,reverse=True)[:5]:
        print(result)
    _,cut,area,models,t = max(candidates)
    cache('test',cut,area,dict(np.load(CACHE.parent/'water-test.npz')))
    print('holdout',models,t,scores(measure(ranked(models,'test')[4],t)))
