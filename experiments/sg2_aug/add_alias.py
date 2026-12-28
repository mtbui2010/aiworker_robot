"""Add a vlaserve alias for the saved checkpoint of a run with the lowest validation loss. usage: add_alias.py [aug|noaug]"""
import os
import re
import sys

FT = __import__('os').path.expandvars('$FT_ROOT')
VARIANT = sys.argv[1] if len(sys.argv) > 1 else 'aug'
NAME = 'pi05_sg2_bin_v3_' + VARIANT
ALIAS = 'sg2-bin-' + VARIANT
KIND = {'aug': 'image augmentation', 'noaug': 'no augmentation'}[VARIANT]
MODELS = __import__('os').path.expandvars('$HOME/.config/vlaserve/models.yaml')

losses = {int(s): float(v) for s, v in re.findall(r'step (\d+): eval_loss=([0-9.]+)', open('%s/logs/%s.log' % (FT, NAME)).read())}
saved = {}
for step, loss in losses.items():
    path = '%s/runs/%s/checkpoints/%06d/pretrained_model' % (FT, NAME, step)
    if os.path.isdir(path):
        saved[step] = (loss, path)
if not saved:
    raise SystemExit('no checkpoint with a validation loss: %s not added' % ALIAS)
step, (loss, path) = min(saved.items(), key=lambda item: item[1][0])
text = open(MODELS).read()
if ALIAS + ':' in text:
    raise SystemExit('%s already in %s: not changed (best now is %s)' % (ALIAS, MODELS, path))
entry = ('  %s:\n'
         '    source: %s\n'
         '    description: pi0.5 expert-only fine-tune on sg2_bin_v3, %s, 32 train / 8 validation episodes, step %d (val loss %.4f).\n'
         '    profile: $HOME/.config/vlaserve/sg2-bin.yaml\n') % (ALIAS, path, KIND, step, loss)
open(MODELS, 'w').write(text.rstrip('\n') + '\n' + entry)
print('added %s: step %d, val loss %.4f' % (ALIAS, step, loss))
