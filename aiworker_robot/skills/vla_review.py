"""The `vla_review` skill: accept or drop the last episode `vla_bin` / `vla_bin_mix` recorded with to_train=True. Moves the robot not at all.

    vla_review::use="good"          use it for training
    vla_review::use="correction"    use it, marked as a correction episode
    vla_review::use="drop"          delete it (cannot be undone)
"""
from ._common import SkillError, answer, skill
from ._vla_episode import EpisodeError, review


@skill
def vla_review(node=None, inputs=None, use=None):
    """Review the last recorded policy episode: use='good' | 'correction' (writes DONE) or 'drop' (deletes it)."""
    choice = str(use if use is not None else inputs or '').strip().lower()
    try:
        folder = review(choice)
    except EpisodeError as exc:
        raise SkillError(str(exc)) from exc
    if folder is None:
        return answer(True, 'noted: "%s" is applied as soon as the episode is saved' % choice, use=choice)
    done = 'deleted: %s' % folder if choice == 'drop' else 'accepted (%s): %s' % (choice, folder)
    return answer(True, 'episode %s' % done, episode=str(folder), use=choice)
