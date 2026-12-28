"""Set of E5/E6: real + room2 + the extra 800 sim episodes, built by build_plan (left untouched: chain_plan may be using it).

usage: build_more.py     same output as `build_plan.py set`; exit 3 = the extra set is not there or not finished
"""
import sys

sys.dont_write_bytecode = True
import build_plan as B

MORE = ('local/sg2_sim_bin_more', B.FT / 'data_more_1224/lerobot/sg2_sim_bin_more')
MORE_EPISODES = 800

B.check_ready(MORE[1], MORE_EPISODES)
B.SETS['more'] = [B.REAL, B.ROOM2, MORE]
B.build('more')
