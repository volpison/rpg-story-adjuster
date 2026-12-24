"""Story lint, the music rule: Save BGM (243), then Play BGM (241) or Fadeout BGM (242), and nothing plays the
saved music again (Replay BGM, 244). Real shapes: Play BGM [{name, volume, pan, pitch}], Fadeout BGM [seconds],
Save BGM [] and Replay BGM []."""
import unittest

from rpg_story_adjuster import lint
from tests.test_lint import END, cmd, game_map, page, rules, run

AUDIO = {"name": "Battle1", "volume": 90, "pan": 0, "pitch": 100}
SAVE, REPLAY = cmd(243, []), cmd(244, [])
PLAY, FADE = cmd(241, [AUDIO]), cmd(242, [10])


def call(number):
    return cmd(117, [number])


def script(text):
    return cmd(355, [text])


def common(*lists):
    return [None] + [{"id": i + 1, "name": f"CE{i + 1}", "list": list(commands) + [END], "switchId": 1, "trigger": 0}
                     for i, commands in enumerate(lists)]


def one_page(commands, extra=None):
    files = {"Map001.json": game_map([page(commands)])}
    if extra is not None:
        files["CommonEvents.json"] = extra
    return rules(run(files), "music-not-restored")


class MusicNotRestoredTests(unittest.TestCase):
    def test_save_then_play_and_nothing_replays(self):
        found = one_page([SAVE, PLAY])
        self.assertEqual(len(found), 1)
        self.assertIn("saves the music (command 1) and then plays other music (command 2)", found[0].message)
        self.assertEqual(found[0].file, "Map001.json")

    def test_save_then_fade_out(self):
        found = one_page([SAVE, FADE])
        self.assertIn("fades the music out (command 2)", found[0].message)

    def test_a_replay_after_the_save_is_fine(self):
        self.assertEqual(one_page([SAVE, PLAY, REPLAY]), [])

    def test_a_replay_in_a_common_event_the_list_calls_is_fine(self):
        self.assertEqual(one_page([SAVE, PLAY, call(1)], common([REPLAY])), [])
        self.assertEqual(one_page([SAVE, PLAY, call(1)], common([call(2)], [REPLAY])), [])

    def test_a_common_event_that_does_not_replay_is_not_enough(self):
        self.assertEqual(len(one_page([SAVE, PLAY, call(1)], common([cmd(101, ["", 0, 0, 2, ""])]))), 1)

    def test_a_replay_before_the_save_does_not_count(self):
        self.assertEqual(len(one_page([REPLAY, SAVE, PLAY])), 1)

    def test_save_alone_or_play_alone_is_not_judged(self):
        self.assertEqual(one_page([SAVE]), [])
        self.assertEqual(one_page([PLAY]), [])
        self.assertEqual(one_page([PLAY, SAVE]), [])

    def test_a_list_that_leaves_the_scene_after_the_change_is_not_judged(self):
        for leave in (cmd(201, [0, 2, 5, 5, 0, 0]), cmd(353, []), cmd(354, [])):
            self.assertEqual(one_page([SAVE, PLAY, leave]), [], leave["code"])
        self.assertEqual(len(one_page([SAVE, cmd(201, [0, 2, 5, 5, 0, 0]), PLAY])), 1)

    def test_a_script_that_mentions_the_music_after_the_save_is_not_judged(self):
        self.assertEqual(one_page([SAVE, PLAY, script("AudioManager.replayBgm($gameSystem.savedBgm());")]), [])
        self.assertEqual(len(one_page([SAVE, PLAY, script("$gameVariables.setValue(1, 2);")])), 1)

    def test_plugin_commands_after_the_save_are_named(self):
        found = one_page([SAVE, PLAY, cmd(357, ["Plug", "Cmd", "Label", {}]), cmd(357, ["Plug", "Cmd", "Label", {}])])
        self.assertIn("It has 2 plugin commands, which the tool cannot read and which may play it again.",
                      found[0].message)

    def test_a_common_event_list_is_judged_too(self):
        files = {"CommonEvents.json": common([SAVE, FADE])}
        found = rules(run(files), "music-not-restored")
        self.assertEqual([f.file for f in found], ["CommonEvents.json"])

    def test_review_every_save_and_change_is_judged_in_order(self):
        # a later episode is not satisfied by the replay of an earlier one
        self.assertEqual(len(one_page([SAVE, PLAY, REPLAY, SAVE, FADE])), 1)
        self.assertEqual(one_page([SAVE, PLAY, REPLAY, SAVE, FADE, REPLAY]), [])
        # a replay before the change does not restore what the change replaces
        self.assertEqual(len(one_page([SAVE, REPLAY, PLAY])), 1)
        # a replay in a common event that is called before the save does not count
        self.assertEqual(len(one_page([call(1), SAVE, PLAY], common([REPLAY]))), 1)
        # ... nor one in a common event called before the change; one called after it does
        self.assertEqual(len(one_page([SAVE, call(1), PLAY], common([REPLAY]))), 1)
        self.assertEqual(one_page([SAVE, PLAY, call(1)], common([REPLAY])), [])
        # a common event called twice counts at each call
        self.assertEqual(one_page([SAVE, call(1), PLAY, call(1)], common([REPLAY])), [])

    def test_review_a_scene_exit_in_a_called_common_event_counts(self):
        for leave in (cmd(201, [0, 2, 5, 5, 0, 0]), cmd(353, []), cmd(354, [])):
            self.assertEqual(one_page([SAVE, PLAY, call(1)], common([leave])), [], leave["code"])
            self.assertEqual(one_page([SAVE, PLAY, call(1)], common([call(2)], [leave])), [], leave["code"])
        # an exit before the change does not excuse it
        self.assertEqual(len(one_page([SAVE, call(1), PLAY], common([cmd(353, [])]))), 1)

    def test_review_a_change_in_a_called_common_event_is_found_and_named(self):
        found = one_page([SAVE, call(1)], common([PLAY]))
        self.assertEqual(len(found), 1)
        self.assertIn("(in a common event it calls)", found[0].message)

    def test_a_scene_exit_inside_a_branch_does_not_excuse_the_other_paths(self):
        # `if ...: transfer` leaves only on one path; on the other the music still does not come back
        branch = cmd(111, [0, 5, 0]), cmd(201, [0, 2, 5, 5, 0, 0], 1), cmd(412, [], 0)
        self.assertEqual(len(one_page([SAVE, PLAY, *branch])), 1)
        # the same exit in a common event, in a branch of it, or called from a branch
        self.assertEqual(len(one_page([SAVE, PLAY, call(1)], common([*branch]))), 1)
        self.assertEqual(len(one_page([SAVE, PLAY, cmd(111, [0, 5, 0]), cmd(117, [1], 1), cmd(412, [], 0)],
                                      common([cmd(201, [0, 2, 5, 5, 0, 0])]))), 1)
        # a sure exit in a common event that is called without a branch still excuses it
        self.assertEqual(one_page([SAVE, PLAY, call(1)], common([cmd(201, [0, 2, 5, 5, 0, 0])])), [])

    def test_review_calls_that_loop_end_and_give_no_verdict(self):
        # a loop between common events is not followed again; a list that is still open there is not judged
        self.assertEqual(one_page([SAVE, PLAY, call(1)], common([call(2)], [call(1)])), [])
        # ... while a loop that is not reached after the change does not hide the finding
        self.assertEqual(len(one_page([call(1), SAVE, PLAY], common([call(2)], [call(1)]))), 1)

    def test_review_an_unfinished_episode_is_kept_when_another_save_starts(self):
        self.assertEqual(len(one_page([SAVE, PLAY, SAVE])), 1)
        found = one_page([SAVE, PLAY, SAVE, FADE, REPLAY])
        self.assertEqual(len(found), 1)
        self.assertIn("saves the music (command 1) and then plays other music (command 2)", found[0].message)
        self.assertEqual(len(one_page([SAVE, PLAY, SAVE, FADE])), 2)
        self.assertEqual(one_page([SAVE, PLAY, REPLAY, SAVE, FADE, REPLAY]), [])

    def test_review_the_limit_applies_to_the_commands_of_the_list_itself(self):
        plugin = cmd(357, ["Plug", "Cmd", "Label", {}])
        self.assertEqual(len(one_page([SAVE, PLAY] + [plugin] * 100)), 1)
        self.assertEqual(one_page([SAVE, PLAY] + [plugin] * 5000), [])

    def test_review_a_save_in_a_called_common_event_loses_the_callers_music(self):
        found = one_page([SAVE, PLAY, call(1), REPLAY], common([SAVE]))
        self.assertEqual(len(found), 1)
        self.assertIn("saves the music (command 1)", found[0].message)
        self.assertEqual(one_page([SAVE, PLAY, REPLAY, call(1)], common([SAVE])), [])

    def test_review_leaves_and_scripts_end_the_verdict_for_earlier_episodes_too(self):
        leave, bgm = cmd(201, [0, 2, 5, 5, 0, 0]), script("AudioManager.fadeOutBgm(2);")
        for end in (leave, bgm):
            self.assertEqual(one_page([SAVE, PLAY, SAVE, end]), [], end["code"])
            self.assertEqual(one_page([SAVE, PLAY, SAVE, PLAY, REPLAY, end]), [], end["code"])
        self.assertEqual(len(one_page([SAVE, PLAY, SAVE, PLAY, REPLAY])), 1)

    def test_review_a_later_replay_does_not_clear_an_earlier_failure(self):
        self.assertEqual(len(one_page([SAVE, PLAY, SAVE, FADE, REPLAY])), 1)

    def test_review_plugin_commands_after_each_pending_save_are_counted(self):
        plugin = cmd(357, ["Plug", "Cmd", "Label", {}])
        found = one_page([SAVE, PLAY, SAVE, PLAY, plugin])
        self.assertEqual(len(found), 2)
        self.assertTrue(all("It has 1 plugin commands" in f.message for f in found))

    def test_review_common_events_calling_each_other_in_a_ring_cost_little(self):
        n = 40
        ring = [[call(i % n + 2), call(i % n + 2)] for i in range(n)]
        ring[-1] = [call(2), call(2)]                     # the last one goes back to the start
        files = {"Map001.json": game_map([page([SAVE, PLAY, call(1)])]), "CommonEvents.json": common(*ring)}
        self.assertEqual(rules(run(files), "music-not-restored"), [])      # and above all: it ends

    def test_it_is_in_the_report_text_and_the_rule_list(self):
        files = {"Map001.json": game_map([page([SAVE, PLAY])])}
        text = "\n".join(lint.render(run(files)))
        self.assertIn("music-not-restored", text)
        self.assertIn("Map001.json · event 1 (EV1) · page 1", text)

    def test_odd_data_does_not_crash(self):
        found = one_page([SAVE, cmd(241, []), cmd(117, []), cmd(357, [])])
        self.assertEqual(len(found), 1)
        self.assertIn("It has 1 plugin commands", found[0].message)


if __name__ == "__main__":
    unittest.main()
