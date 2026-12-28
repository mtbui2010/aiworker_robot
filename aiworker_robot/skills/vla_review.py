"""The `vla_review` skill: accept or drop the last episode `vla_bin` / `vla_bin_mix` recorded with to_train=True. Moves nothing.

    vla_review::use="good"          use it for training
    vla_review::use="correction"    use it, marked as a correction episode
    vla_review::use="drop"          move it to trash/ next to raw/ (nothing is deleted)
"""
from ._common import SkillError, answer, fail, skill
from ._vla_episode import REVIEW_QUESTION, EpisodeError, EpisodeSaving, review, review_choices


@skill
def vla_review(node=None, inputs=None, use=None):
    """Review the last recorded policy episode: use='good' | 'correction' (writes DONE) or 'drop' (moves it to trash/)."""
    choice = str(use if use is not None else inputs or '').strip().lower()
    try:
        folder = review(choice)
    except EpisodeSaving as exc:  # offer the same choices again: the person only has to press once more
        return fail('software', 'vla_review: %s' % exc, choices=review_choices(), question=REVIEW_QUESTION)
    except EpisodeError as exc:
        raise SkillError(str(exc)) from exc
    done = 'moved to %s' % folder if choice == 'drop' else 'accepted (%s): %s' % (choice, folder)
    return answer(True, 'episode %s' % done, episode=str(folder), use=choice)
