"""Story lint: each rule on a small invented project, with the real shapes of MZ's parameters
(Show Picture [number, name, origin, designation, x, y, scale x, scale y, opacity, blend], Erase Picture [number],
Control Switches [first, last, 0 on / 1 off], Control Self Switch [letter, 0 on / 1 off], Control Variables
[first, last, operation, operand type, operand], Common Event [id], script [text])."""
import unittest

from rpg_story_adjuster import lint
from rpg_story_adjuster.walker import walk_files


def cmd(code, params, indent=0):
    return {"code": code, "indent": indent, "parameters": params}


END = cmd(0, [])


def show(number):
    return cmd(231, [number, "Pic", 0, 0, 0, 0, 100, 100, 255, 0])


def erase(number):
    return cmd(235, [number])


def switch(number, on):
    return cmd(121, [number, number, 0 if on else 1])


def var_const(number, value):
    return cmd(122, [number, number, 0, 0, value])


def var_from(number, other):
    return cmd(122, [number, number, 0, 1, other])


def page(commands, trigger=0, **conditions):
    base = {"actorId": 1, "actorValid": False, "itemId": 1, "itemValid": False, "selfSwitchCh": "A",
            "selfSwitchValid": False, "switch1Id": 1, "switch1Valid": False, "switch2Id": 1, "switch2Valid": False,
            "variableId": 1, "variableValid": False, "variableValue": 0}
    base.update(conditions)
    return {"conditions": base, "list": list(commands) + [END], "trigger": trigger,
            "moveRoute": {"list": [{"code": 0, "parameters": []}]}}


def game_map(*events):
    return {"data": [0], "events": [None] + [
        {"id": i + 1, "name": f"EV{i + 1}", "pages": pages} for i, pages in enumerate(events)]}


def run(files):
    return lint.lint(files, walk_files(files))


def rules(report, rule):
    return [f for f in report.findings if f.rule == rule]


class PicturesPartlyErasedTests(unittest.TestCase):
    def test_a_list_that_erases_only_some_of_what_it_shows(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(1)])])}
        found = rules(run(files), "pictures-partly-erased")
        self.assertEqual(len(found), 1)
        self.assertIn("nothing erases 2", found[0].message)
        self.assertIn("event 1", found[0].where)

    def test_a_list_that_erases_everything_it_shows_is_fine(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(2), erase(1)])])}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])

    def test_a_list_that_erases_nothing_is_left_to_the_other_rule(self):
        files = {"Map001.json": game_map([page([show(1), show(2)])])}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])

    def test_a_picture_erased_by_a_common_event_it_calls_counts(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(1), cmd(117, [1])])]),
                 "CommonEvents.json": [None, {"id": 1, "name": "Clear", "switchId": 1, "trigger": 0,
                                              "list": [erase(2), END]}]}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])

    def test_a_common_event_that_calls_itself_does_not_hang(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(1), cmd(117, [1])])]),
                 "CommonEvents.json": [None, {"id": 1, "name": "Loop", "switchId": 1, "trigger": 0,
                                              "list": [cmd(117, [1]), erase(2), END]}]}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])

    def test_a_script_that_erases_by_a_written_number_counts(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(1), cmd(355, ["$gameScreen.erasePicture(2);"])])])}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])


class PartlyErasedNoiseTests(unittest.TestCase):
    def test_a_setup_list_that_ends_by_showing_is_not_a_cleanup(self):
        files = {"Map001.json": game_map([page([erase(1), show(1), show(2), show(3)])])}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])

    def test_a_list_that_erases_only_a_few_of_many_is_not_a_cleanup(self):
        files = {"Map001.json": game_map([page([show(1), show(2), show(3), show(4), erase(1)])])}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])

    def test_a_cleanup_that_misses_one_of_many_is_reported(self):
        files = {"Map001.json": game_map([page([show(1), show(2), show(3), show(4), erase(1), erase(2), erase(3)])])}
        self.assertEqual(len(rules(run(files), "pictures-partly-erased")), 1)


class PicturesNeverErasedTests(unittest.TestCase):
    def test_a_picture_nothing_erases(self):
        files = {"Map001.json": game_map([page([show(7)])])}
        found = rules(run(files), "picture-never-erased")
        self.assertEqual(len(found), 1)
        self.assertIn("picture 7", found[0].message)

    def test_erased_in_another_file_is_fine(self):
        files = {"Map001.json": game_map([page([show(7)])]), "Map002.json": game_map([page([erase(7)])])}
        self.assertEqual(rules(run(files), "picture-never-erased"), [])

    def test_a_computed_script_erase_is_reported_as_not_looked_at(self):
        files = {"Map001.json": game_map([page([show(7), cmd(355, ["$gameScreen.erasePicture(n);"])])])}
        report = run(files)
        self.assertTrue(any("worked out when the game runs" in note for note in report.not_checked))

    def test_plugin_commands_are_counted_as_not_looked_at(self):
        files = {"Map001.json": game_map([page([cmd(357, ["Plugin", "Cmd", "Label", {}]), show(7)])])}
        self.assertTrue(any("1 plugin commands" in note for note in run(files).not_checked))


class AutorunTests(unittest.TestCase):
    def test_an_autorun_page_with_nothing_that_ends_it(self):
        files = {"Map001.json": game_map([page([switch(9, True)], trigger=3)])}
        found = rules(run(files), "autorun-never-ends")
        self.assertEqual(len(found), 1)
        self.assertIn("no condition", found[0].message)

    def test_an_autorun_page_that_turns_its_own_switch_off(self):
        files = {"Map001.json": game_map([page([switch(5, False)], trigger=3, switch1Valid=True, switch1Id=5)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_an_autorun_page_that_keeps_its_switch_on(self):
        files = {"Map001.json": game_map([page([switch(6, True)], trigger=3, switch1Valid=True, switch1Id=5)])}
        found = rules(run(files), "autorun-never-ends")
        self.assertEqual(len(found), 1)
        self.assertIn("switch 5 is on", found[0].message)

    def test_a_range_of_switches_that_includes_it_turns_it_off(self):
        files = {"Map001.json": game_map([page([cmd(121, [1, 9, 1])], trigger=3, switch1Valid=True, switch1Id=5)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_erase_event_and_self_switch_and_transfer_end_it(self):
        for ending in (cmd(214, []), cmd(201, [0, 2, 0, 0, 0, 0, 0])):
            files = {"Map001.json": game_map([page([ending], trigger=3)])}
            self.assertEqual(rules(run(files), "autorun-never-ends"), [], ending)

    def test_a_self_switch_write_ends_it_only_when_a_page_can_use_it(self):
        alone = {"Map001.json": game_map([page([cmd(123, ["A", 0])], trigger=3)])}
        self.assertEqual(len(rules(run(alone), "autorun-never-ends")), 1)       # nothing selects another page
        with_next = {"Map001.json": game_map([page([cmd(123, ["A", 0])], trigger=3),
                                              page([cmd(108, ["x"])], selfSwitchValid=True)])}
        self.assertEqual(rules(run(with_next), "autorun-never-ends"), [])
        own = {"Map001.json": game_map([page([cmd(123, ["A", 1])], trigger=3, selfSwitchValid=True)])}
        self.assertEqual(rules(run(own), "autorun-never-ends"), [])

    def test_in_a_common_event_erase_event_and_self_switch_do_nothing(self):
        for ending in (cmd(214, []), cmd(123, ["A", 0])):
            files = {"CommonEvents.json": [None, {"id": 1, "name": "X", "switchId": 4, "trigger": 1,
                                                  "list": [ending, END]}]}
            self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1, ending)

    def test_an_empty_autorun_common_event_is_reported_but_an_empty_map_page_is_not(self):
        files = {"CommonEvents.json": [None, {"id": 1, "name": "Empty", "switchId": 4, "trigger": 1, "list": [END]}]}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)

    def test_a_variable_condition_ended_by_writing_the_variable(self):
        files = {"Map001.json": game_map([page([var_const(3, 0)], trigger=3, variableValid=True, variableId=3,
                                               variableValue=1)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_an_empty_page_is_never_started_by_the_engine(self):
        files = {"Map001.json": game_map([page([], trigger=3)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_a_parallel_page_is_not_an_autorun(self):
        files = {"Map001.json": game_map([page([switch(9, True)], trigger=4)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_a_page_that_needs_an_actor_is_not_judged(self):
        files = {"Map001.json": game_map([page([switch(9, True)], trigger=3, actorValid=True, actorId=2)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_an_autorun_common_event(self):
        files = {"CommonEvents.json": [None, {"id": 1, "name": "Stuck", "switchId": 4, "trigger": 1,
                                              "list": [switch(8, True), END]}]}
        found = rules(run(files), "autorun-never-ends")
        self.assertEqual(len(found), 1)
        self.assertIn("switch 4 is on", found[0].message)


class RobustnessTests(unittest.TestCase):
    def chain(self, length, both_branches=False):
        events = [None]
        for number in range(1, length + 1):
            calls = [cmd(117, [number + 1])] * (2 if both_branches else 1)
            events.append({"id": number, "name": f"C{number}", "switchId": 1, "trigger": 0,
                           "list": calls + [END]})
        events.append({"id": length + 1, "name": "End", "switchId": 1, "trigger": 0, "list": [erase(2), END]})
        return events

    def test_a_very_long_chain_of_common_events_does_not_overflow_the_stack(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(1), cmd(117, [1])])]),
                 "CommonEvents.json": self.chain(1500)}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])

    def test_common_events_that_call_the_next_one_twice_are_not_walked_twice_over(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(1), cmd(117, [1])])]),
                 "CommonEvents.json": self.chain(40, both_branches=True)}
        import time
        started = time.perf_counter()
        report = run(files)
        self.assertLess(time.perf_counter() - started, 2.0)
        self.assertEqual(rules(report, "pictures-partly-erased"), [])

    def test_a_script_with_a_non_ascii_digit_does_not_stop_the_report(self):
        files = {"Map001.json": game_map([page([show(7), cmd(355, ["$gameScreen.erasePicture(\u00b2);"])])])}
        report = run(files)
        self.assertEqual(len(rules(report, "picture-never-erased")), 1)
        self.assertTrue(any("worked out when the game runs" in note for note in report.not_checked))


class ReviewRoundTwoTests(unittest.TestCase):
    def test_file_option_places_a_picture_in_the_chosen_file(self):
        files = {"Map001.json": game_map([page([show(7)])]), "Map002.json": game_map([page([show(7)])])}
        walk = walk_files(files)
        found = lint.lint(files, walk, "Map002.json").findings
        self.assertEqual([f.file for f in found if f.rule == "picture-never-erased"], ["Map002.json"])

    def test_an_erase_in_another_file_still_counts_with_the_file_option(self):
        files = {"Map001.json": game_map([page([show(7)])]), "Map002.json": game_map([page([erase(7)])])}
        found = lint.lint(files, walk_files(files), "Map001.json").findings
        self.assertEqual([f for f in found if f.rule == "picture-never-erased"], [])

    def test_conditions_with_values_of_another_shape_do_not_crash(self):
        game = game_map([
            page([cmd(108, ["x"])], trigger=4, switch1Valid=True, switch1Id=5, variableValid=True, variableId=97,
                 variableValue=[1]),
            page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5, variableValid=True, variableId=97,
                 variableValue="2", selfSwitchValid=True, selfSwitchCh=["A"], itemValid=True, itemId=[1])])
        run({"Map001.json": game})                                      # no exception

    def test_a_script_that_only_reads_state_does_not_end_the_page(self):
        reads = game_map([page([cmd(355, ["$gameSwitches.value(9);"])], trigger=3, switch1Valid=True, switch1Id=5)])
        self.assertEqual(len(rules(run({"Map001.json": reads}), "autorun-never-ends")), 1)
        writes = game_map([page([cmd(355, ["$gameSwitches.setValue(5, false);"])], trigger=3,
                                switch1Valid=True, switch1Id=5)])
        self.assertEqual(rules(run({"Map001.json": writes}), "autorun-never-ends"), [])

    def test_a_self_switch_write_ends_the_page_only_when_it_turns_its_own_letter_off(self):
        def run_with(write):
            game = game_map([page([write], trigger=3, selfSwitchValid=True, selfSwitchCh="A"),
                             page([cmd(108, ["x"])], selfSwitchValid=True, selfSwitchCh="B")])
            return len(rules(run({"Map001.json": game}), "autorun-never-ends"))
        self.assertEqual(run_with(cmd(123, ["B", 1])), 1)     # another letter, off: nothing
        self.assertEqual(run_with(cmd(123, ["A", 0])), 1)     # its own letter, on: still runs
        self.assertEqual(run_with(cmd(123, ["A", 1])), 0)     # its own letter off: ends
        self.assertEqual(run_with(cmd(123, ["B", 0])), 0)     # the letter a later page needs, on: hands over

    def test_a_write_inside_a_branch_is_not_certain(self):
        later = {"variableValid": True, "variableId": 97, "variableValue": 1}
        game = game_map([
            page([cmd(111, [0, 8, 0], 0), cmd(122, [97, 97, 0, 0, 2], 1), cmd(0, [], 1), cmd(412, [])],
                 trigger=4, switch1Valid=True, switch1Id=5),
            page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5, **later)])
        self.assertEqual(len(rules(run({"Map001.json": game}), "switch-left-on")), 1)

    def test_a_write_made_by_a_called_common_event_is_not_ordered_with_the_callers(self):
        later = {"variableValid": True, "variableId": 97, "variableValue": 1}
        game = game_map([
            page([cmd(117, [1]), var_const(97, 0)], trigger=4, switch1Valid=True, switch1Id=5),
            page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5, **later)])
        files = {"Map001.json": game,
                 "CommonEvents.json": [None, {"id": 1, "name": "Set", "switchId": 1, "trigger": 0,
                                              "list": [var_const(97, 2), END]}]}
        self.assertEqual(len(rules(run(files), "switch-left-on")), 1)


class ReviewRoundThreeTests(unittest.TestCase):
    def test_a_script_with_a_very_long_number_does_not_stop_the_report(self):
        long = "9" * 5000
        files = {"Map001.json": game_map([page([cmd(355, [f"$gameScreen.erasePicture({long});"]),
                                                cmd(355, [f"$gameMap.event({long}).start();"])],
                                               trigger=3, switch1Valid=True, switch1Id=5)])}
        report = run(files)                                              # no exception
        self.assertEqual(len(rules(report, "autorun-never-ends")), 1)
        self.assertTrue(any("worked out" in note for note in report.not_checked))

    def test_a_write_that_cannot_reach_the_threshold_is_not_a_hand_over(self):
        def run_with(write):
            game = game_map([page([write], trigger=3),
                             page([cmd(108, ["x"])], variableValid=True, variableId=5, variableValue=3)])
            return len(rules(run({"Map001.json": game}), "autorun-never-ends"))
        self.assertEqual(run_with(var_const(5, 0)), 1)                  # 0 is below 3
        self.assertEqual(run_with(var_const(5, 3)), 0)
        self.assertEqual(run_with(cmd(122, [5, 5, 1, 0, 0])), 1)        # add nothing
        self.assertEqual(run_with(cmd(122, [5, 5, 2, 0, 4])), 1)        # subtract
        self.assertEqual(run_with(var_from(5, 9)), 0)                   # not known: may reach it

    def test_party_and_item_changes_must_be_the_right_one_and_an_addition(self):
        def run_with(write, **later):
            game = game_map([page([write], trigger=3), page([cmd(108, ["x"])], **later)])
            return len(rules(run({"Map001.json": game}), "autorun-never-ends"))
        self.assertEqual(run_with(cmd(129, [2, 0, 0]), actorValid=True, actorId=2), 0)
        self.assertEqual(run_with(cmd(129, [3, 0, 0]), actorValid=True, actorId=2), 1)    # another actor
        self.assertEqual(run_with(cmd(129, [2, 1, 0]), actorValid=True, actorId=2), 1)    # removed
        self.assertEqual(run_with(cmd(126, [4, 0, 0, 1]), itemValid=True, itemId=4), 0)
        self.assertEqual(run_with(cmd(126, [4, 1, 0, 1]), itemValid=True, itemId=4), 1)   # decreased
        self.assertEqual(run_with(cmd(126, [5, 0, 0, 1]), itemValid=True, itemId=4), 1)   # another item

    def test_a_later_page_with_a_lower_threshold_overrides_the_earlier_one(self):
        files = {"Map001.json": game_map([
            page([cmd(108, ["x"])], trigger=3, variableValid=True, variableId=97, variableValue=2),
            page([cmd(108, ["y"])], variableValid=True, variableId=97, variableValue=1)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])
        files = {"Map001.json": game_map([
            page([cmd(108, ["x"])], trigger=3, variableValid=True, variableId=97, variableValue=1),
            page([cmd(108, ["y"])], variableValid=True, variableId=97, variableValue=2)])}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)    # a higher threshold does not override

    def test_an_uncertain_off_undoes_a_sure_on(self):
        def run_with(commands):
            game = game_map([
                page(commands, trigger=4, switch1Valid=True, switch1Id=5),
                page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5, switch2Valid=True, switch2Id=8)])
            return len(rules(run({"Map001.json": game}), "switch-left-on"))
        branch_off = [switch(8, True), cmd(111, [0, 9, 0]), cmd(121, [8, 8, 1], 1), cmd(0, [], 1), cmd(412, [])]
        self.assertEqual(run_with(branch_off), 1)                        # it may be OFF at the end
        self.assertEqual(run_with(branch_off + [switch(8, True)]), 0)    # a later sure ON restores it
        self.assertEqual(run_with([switch(8, True)]), 0)

    def test_the_limit_note_says_which_started_events_are_followed(self):
        note = run({"Map001.json": game_map([page([cmd(108, ["x"])])])}).not_checked[-1]
        self.assertIn("$gameMap.event(65).start()", note)


class ReviewRoundFourTests(unittest.TestCase):
    def test_an_overridden_page_of_a_started_event_does_not_count(self):
        files = {"Map001.json": game_map(
            [page([cmd(355, ["$gameMap.event(2).start();"])], trigger=3, switch1Valid=True, switch1Id=5)],
            [page([switch(5, False)]), page([cmd(108, ["only this page runs"])])])}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)

    def test_an_action_page_can_be_the_cleanup_page(self):
        game = game_map([
            page([cmd(108, ["wait"])], trigger=4, switch1Valid=True, switch1Id=5),
            page([switch(5, False)], trigger=0, switch1Valid=True, switch1Id=5,
                 variableValid=True, variableId=97, variableValue=1)])
        found = rules(run({"Map001.json": game}), "switch-left-on")
        self.assertEqual(len(found), 1)
        self.assertIn("page 1", found[0].where)

    def test_a_page_that_is_not_parallel_or_autorun_is_not_reported_itself(self):
        game = game_map([
            page([cmd(108, ["talk"])], trigger=0, switch1Valid=True, switch1Id=5),
            page([switch(5, False)], trigger=0, switch1Valid=True, switch1Id=5,
                 variableValid=True, variableId=97, variableValue=1)])
        self.assertEqual(rules(run({"Map001.json": game}), "switch-left-on"), [])

    def test_an_off_followed_by_an_on_is_not_cleanup(self):
        off_on = game_map([page([switch(5, False), switch(5, True)], trigger=3, switch1Valid=True, switch1Id=5)])
        self.assertEqual(len(rules(run({"Map001.json": off_on}), "autorun-never-ends")), 1)
        on_off = game_map([page([switch(5, True), switch(5, False)], trigger=3, switch1Valid=True, switch1Id=5)])
        self.assertEqual(rules(run({"Map001.json": on_off}), "autorun-never-ends"), [])

    def test_an_on_followed_by_an_off_is_not_a_hand_over(self):
        def run_with(commands):
            game = game_map([page(commands, trigger=3),
                             page([cmd(108, ["x"])], switch1Valid=True, switch1Id=8)])
            return len(rules(run({"Map001.json": game}), "autorun-never-ends"))
        self.assertEqual(run_with([switch(8, True), switch(8, False)]), 1)
        self.assertEqual(run_with([switch(8, False), switch(8, True)]), 0)

    def test_a_variable_write_that_keeps_the_condition_true_is_not_an_ending(self):
        def run_with(write):
            game = game_map([page([write], trigger=3, variableValid=True, variableId=3, variableValue=1)])
            return len(rules(run({"Map001.json": game}), "autorun-never-ends"))
        self.assertEqual(run_with(var_const(3, 1)), 1)                  # still "at least 1"
        self.assertEqual(run_with(var_const(3, 0)), 0)                  # below it: ends
        self.assertEqual(run_with(cmd(122, [3, 3, 1, 0, 1])), 1)        # add 1: still true
        self.assertEqual(run_with(cmd(122, [3, 3, 2, 0, 1])), 0)        # subtract 1: may end
        self.assertEqual(run_with(var_from(3, 9)), 0)                   # not known


class ReviewRoundFiveTests(unittest.TestCase):
    def test_a_commented_or_quoted_erase_call_is_not_an_erase(self):
        for text in ("// $gameScreen.erasePicture(3);", "/* $gameScreen.erasePicture(3); */",
                     '$gameMessage.add("$gameScreen.erasePicture(3)");'):
            files = {"Map001.json": game_map([page([show(3), cmd(355, [text])])])}
            self.assertEqual(len(rules(run(files), "picture-never-erased")), 1, text)
        files = {"Map001.json": game_map([page([show(3), cmd(355, ["$gameScreen.erasePicture(3); // later"])])])}
        self.assertEqual(rules(run(files), "picture-never-erased"), [])

    def test_a_script_erase_counts_in_the_cleanup_tail(self):
        files = {"Map001.json": game_map([page([show(1), show(2), cmd(355, ["$gameScreen.erasePicture(1);"]),
                                                cmd(655, ["$gameScreen.erasePicture(2);"]), show(3)])])}
        self.assertEqual(rules(run(files), "pictures-partly-erased"), [])    # ends by showing: a setup
        files = {"Map001.json": game_map([page([show(1), show(2), show(3), cmd(355, ["$gameScreen.erasePicture(1);"]),
                                                cmd(355, ["$gameScreen.erasePicture(2);"])])])}
        self.assertEqual(len(rules(run(files), "pictures-partly-erased")), 1)

    def test_a_later_write_that_undoes_an_enabling_one_is_not_a_hand_over(self):
        def run_with(commands, **later):
            game = game_map([page(commands, trigger=3), page([cmd(108, ["x"])], **later)])
            return len(rules(run({"Map001.json": game}), "autorun-never-ends"))
        var = dict(variableValid=True, variableId=5, variableValue=3)
        self.assertEqual(run_with([var_const(5, 3), var_const(5, 0)], **var), 1)
        self.assertEqual(run_with([var_const(5, 0), var_const(5, 3)], **var), 0)
        add_remove = [cmd(129, [2, 0, 0]), cmd(129, [2, 1, 0])]
        self.assertEqual(run_with(add_remove, actorValid=True, actorId=2), 1)
        self.assertEqual(run_with(add_remove[::-1], actorValid=True, actorId=2), 0)
        up_down = [cmd(126, [4, 0, 0, 1]), cmd(126, [4, 1, 0, 1])]
        self.assertEqual(run_with(up_down, itemValid=True, itemId=4), 1)

    def test_a_condition_that_is_restored_before_the_refresh_is_not_an_ending(self):
        def run_with(commands, **cond):
            game = game_map([page(commands, trigger=3, **cond)])
            return len(rules(run({"Map001.json": game}), "autorun-never-ends"))
        own = dict(selfSwitchValid=True, selfSwitchCh="A")
        self.assertEqual(run_with([cmd(123, ["A", 1]), cmd(123, ["A", 0])], **own), 1)
        self.assertEqual(run_with([cmd(123, ["A", 0]), cmd(123, ["A", 1])], **own), 0)
        var = dict(variableValid=True, variableId=3, variableValue=1)
        self.assertEqual(run_with([var_const(3, 0), var_const(3, 1)], **var), 1)
        self.assertEqual(run_with([var_const(3, 1), var_const(3, 0)], **var), 0)

    def test_a_write_after_a_possible_exit_is_not_certain(self):
        later = {"variableValid": True, "variableId": 97, "variableValue": 1}
        game = game_map([
            page([cmd(111, [0, 8, 0]), cmd(115, [], 1), cmd(0, [], 1), cmd(412, []), var_const(97, 2)],
                 trigger=4, switch1Valid=True, switch1Id=5),
            page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5, **later)])
        self.assertEqual(len(rules(run({"Map001.json": game}), "switch-left-on")), 1)

    def test_shadowed_pages_are_left_out_of_switch_left_on(self):
        later = {"variableValid": True, "variableId": 97, "variableValue": 1}
        game = game_map([
            page([cmd(108, ["wait"])], trigger=4, switch1Valid=True, switch1Id=5),
            page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5, **later),
            page([cmd(108, ["always wins"])], trigger=0)])
        self.assertEqual(rules(run({"Map001.json": game}), "switch-left-on"), [])


class StartedEventTests(unittest.TestCase):
    """A script `$gameMap.event(N).start()` runs another event of the map; what that event does counts."""

    def dispatcher(self, target_commands):
        return {"Map001.json": game_map(
            [page([cmd(355, ["$gameMap.event(2).start();"])], trigger=3, switch1Valid=True, switch1Id=5)],
            [page(target_commands)])}

    def test_the_started_event_turns_the_switch_off(self):
        self.assertEqual(rules(run(self.dispatcher([switch(5, False)])), "autorun-never-ends"), [])

    def test_the_started_event_does_not_end_it(self):
        found = rules(run(self.dispatcher([cmd(108, ["nothing"])])), "autorun-never-ends")
        self.assertEqual(len(found), 1)
        self.assertIn("starts event 2", found[0].message)

    def test_erase_event_in_the_started_event_does_not_end_the_dispatcher(self):
        self.assertEqual(len(rules(run(self.dispatcher([cmd(214, [])])), "autorun-never-ends")), 1)

    def test_a_started_event_that_is_not_there_is_not_a_crash(self):
        files = {"Map001.json": game_map([
            page([cmd(355, ["$gameMap.event(9).start();"])], trigger=3, switch1Valid=True, switch1Id=5)])}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)


class HandOverTests(unittest.TestCase):
    """MZ runs the last page whose conditions hold: a page that makes a later page's conditions true is replaced."""

    def test_a_page_that_turns_on_the_switch_of_a_later_page_hands_over(self):
        files = {"Map001.json": game_map([
            page([switch(147, True)], trigger=3, switch1Valid=True, switch1Id=146),
            page([cmd(108, ["next step"])], switch1Valid=True, switch1Id=147)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_a_page_with_no_condition_that_turns_on_the_next_pages_switch_hands_over(self):
        files = {"Map001.json": game_map([
            page([switch(658, True)], trigger=3),
            page([cmd(108, ["go"])], switch1Valid=True, switch1Id=658)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_the_switch_must_be_the_one_the_later_page_needs(self):
        files = {"Map001.json": game_map([
            page([switch(148, True)], trigger=3, switch1Valid=True, switch1Id=146),
            page([cmd(108, ["next step"])], switch1Valid=True, switch1Id=147)])}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)

    def test_turning_the_switch_off_does_not_hand_over(self):
        files = {"Map001.json": game_map([
            page([switch(147, False)], trigger=3, switch1Valid=True, switch1Id=146),
            page([cmd(108, ["x"])], switch1Valid=True, switch1Id=147)])}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)

    def test_every_missing_condition_of_the_later_page_must_be_made_true(self):
        files = {"Map001.json": game_map([
            page([switch(147, True)], trigger=3, switch1Valid=True, switch1Id=146),
            page([cmd(108, ["x"])], switch1Valid=True, switch1Id=147, switch2Valid=True, switch2Id=150)])}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)

    def test_a_variable_or_party_change_can_hand_over(self):
        by_variable = {"Map001.json": game_map([
            page([var_const(5, 3)], trigger=3),
            page([cmd(108, ["x"])], variableValid=True, variableId=5, variableValue=3)])}
        by_party = {"Map001.json": game_map([
            page([cmd(129, [2, 0, 0])], trigger=3),
            page([cmd(108, ["x"])], actorValid=True, actorId=2)])}
        self.assertEqual(rules(run(by_variable), "autorun-never-ends"), [])
        self.assertEqual(rules(run(by_party), "autorun-never-ends"), [])

    def test_a_page_that_a_later_page_always_overrides_never_starts(self):
        files = {"Map001.json": game_map([
            page([cmd(108, ["x"])], trigger=3),
            page([cmd(108, ["y"])], trigger=3, switch1Valid=True, switch1Id=5),
            page([cmd(108, ["z"])])])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])     # the last page has no condition and wins

    def test_a_later_page_with_a_condition_the_earlier_one_lacks_does_not_shadow_it(self):
        files = {"Map001.json": game_map([
            page([cmd(108, ["x"])], trigger=3),
            page([cmd(108, ["y"])], switch1Valid=True, switch1Id=5)])}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)

    def test_an_earlier_page_is_not_a_hand_over_target(self):
        files = {"Map001.json": game_map([
            page([cmd(108, ["x"])], switch1Valid=True, switch1Id=147),
            page([switch(147, True)], trigger=3, switch1Valid=True, switch1Id=146)])}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)


class AutorunReachTests(unittest.TestCase):
    def test_a_common_event_it_calls_may_turn_the_switch_off(self):
        files = {"Map001.json": game_map([page([cmd(117, [1])], trigger=3, switch1Valid=True, switch1Id=5)]),
                 "CommonEvents.json": [None, {"id": 1, "name": "Off", "switchId": 1, "trigger": 0,
                                              "list": [switch(5, False), END]}]}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_a_common_event_it_calls_that_does_nothing_does_not_help(self):
        files = {"Map001.json": game_map([page([cmd(117, [1])], trigger=3, switch1Valid=True, switch1Id=5)]),
                 "CommonEvents.json": [None, {"id": 1, "name": "Nothing", "switchId": 1, "trigger": 0,
                                              "list": [cmd(108, ["x"]), END]}]}
        self.assertEqual(len(rules(run(files), "autorun-never-ends")), 1)

    def test_a_script_that_writes_switches_may_end_it(self):
        script = cmd(355, ["$gameSwitches.setValue(5, false);"])
        files = {"Map001.json": game_map([page([script], trigger=3, switch1Valid=True, switch1Id=5)])}
        self.assertEqual(rules(run(files), "autorun-never-ends"), [])

    def test_plugin_commands_in_the_page_are_named_in_the_message(self):
        plugin = cmd(357, ["Plugin", "Cmd", "Label", {}])
        files = {"Map001.json": game_map([page([plugin, plugin], trigger=3, switch1Valid=True, switch1Id=5)])}
        found = rules(run(files), "autorun-never-ends")
        self.assertEqual(len(found), 1)
        self.assertIn("2 plugin commands", found[0].message)


class SwitchLeftOnTests(unittest.TestCase):
    def pages(self, first_commands, later_commands=None, later_conditions=None):
        later_commands = later_commands if later_commands is not None else [switch(5, False)]
        later_conditions = later_conditions if later_conditions is not None else {
            "variableValid": True, "variableId": 97, "variableValue": 1}
        return game_map([
            page(first_commands, trigger=4, switch1Valid=True, switch1Id=5),
            page(later_commands, trigger=4, switch1Valid=True, switch1Id=5, **later_conditions)])

    def test_the_first_page_never_turns_the_switch_off(self):
        files = {"Map001.json": self.pages([cmd(108, ["wait"])])}
        found = rules(run(files), "switch-left-on")
        self.assertEqual(len(found), 1)
        self.assertIn("variable 97 is at least 1", found[0].message)
        self.assertIn("page 1", found[0].where)
        self.assertNotIn("not known here", found[0].message)

    def test_it_says_so_when_the_page_writes_that_variable_from_something_else(self):
        files = {"Map001.json": self.pages([var_from(97, 2715)])}
        found = rules(run(files), "switch-left-on")
        self.assertEqual(len(found), 1)
        self.assertIn("not known here", found[0].message)

    def test_a_later_write_wins_over_an_earlier_one(self):
        files = {"Map001.json": self.pages([var_const(97, 2), var_from(97, 2715)])}
        self.assertEqual(len(rules(run(files), "switch-left-on")), 1)
        files = {"Map001.json": self.pages([var_from(97, 2715), var_const(97, 2)])}
        self.assertEqual(rules(run(files), "switch-left-on"), [])
        game = game_map([page([switch(8, True), switch(8, False)], trigger=4, switch1Valid=True, switch1Id=5),
                         page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5,
                              switch2Valid=True, switch2Id=8)])
        self.assertEqual(len(rules(run({"Map001.json": game}), "switch-left-on")), 1)

    def test_a_lower_threshold_is_not_stricter(self):
        game = game_map([page([cmd(108, ["x"])], trigger=4, switch1Valid=True, switch1Id=5,
                              variableValid=True, variableId=97, variableValue=2),
                         page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5,
                              variableValid=True, variableId=97, variableValue=1)])
        self.assertEqual(rules(run({"Map001.json": game}), "switch-left-on"), [])
        game["events"][1]["pages"][1]["conditions"]["variableValue"] = 3
        self.assertEqual(len(rules(run({"Map001.json": game}), "switch-left-on")), 1)

    def test_a_page_that_sets_the_variable_itself_is_a_sequence(self):
        files = {"Map001.json": self.pages([var_const(97, 2)])}
        self.assertEqual(rules(run(files), "switch-left-on"), [])

    def test_a_page_that_turns_the_switch_off_is_fine(self):
        files = {"Map001.json": self.pages([switch(5, False)])}
        self.assertEqual(rules(run(files), "switch-left-on"), [])

    def test_a_later_page_without_a_stricter_condition_is_not_a_gap(self):
        files = {"Map001.json": self.pages([cmd(108, ["x"])], later_conditions={})}
        self.assertEqual(rules(run(files), "switch-left-on"), [])

    def test_a_later_page_that_does_not_turn_it_off_is_not_a_finding(self):
        files = {"Map001.json": self.pages([cmd(108, ["x"])], later_commands=[cmd(108, ["y"])])}
        self.assertEqual(rules(run(files), "switch-left-on"), [])

    def test_a_page_that_turns_the_later_switch_on_is_a_sequence(self):
        game = game_map([page([switch(8, True)], trigger=4, switch1Valid=True, switch1Id=5),
                         page([switch(5, False)], trigger=4, switch1Valid=True, switch1Id=5,
                              switch2Valid=True, switch2Id=8)])
        self.assertEqual(rules(run({"Map001.json": game}), "switch-left-on"), [])

    def test_pages_that_are_not_parallel_or_autorun_are_not_looked_at(self):
        game = game_map([page([cmd(108, ["x"])], trigger=0, switch1Valid=True, switch1Id=5),
                         page([switch(5, False)], trigger=0, switch1Valid=True, switch1Id=5,
                              variableValid=True, variableId=97, variableValue=1)])
        self.assertEqual(rules(run({"Map001.json": game}), "switch-left-on"), [])


class ReportTests(unittest.TestCase):
    def test_an_empty_project_says_nothing_was_found(self):
        lines = lint.render(run({}))
        self.assertIn("Nothing to look at", "\n".join(lines))
        self.assertIn("Not looked at:", "\n".join(lines))

    def test_the_text_names_the_rule_the_place_and_how_many_there_are(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(1)])])}
        text = "\n".join(lint.render(run(files)))
        self.assertIn("pictures-partly-erased", text)
        self.assertIn("Map001.json · event 1 (EV1) · page 1", text)
        self.assertIn("nothing was changed", text)
        self.assertIn("Looked at 1 command list.", text)

    def test_a_long_list_is_cut_and_counted(self):
        events = [[page([show(n), show(n + 100), erase(n)])] for n in range(1, 6)]
        text = "\n".join(lint.render(run({"Map001.json": game_map(*events)}), limit=2))
        self.assertIn("... and 3 more different findings", text)

    def test_findings_with_the_same_message_are_shown_once_with_their_places(self):
        events = [[page([show(1), show(2), erase(1)])] for _ in range(3)]
        text = "\n".join(lint.render(run({"Map001.json": game_map(*events)})))
        self.assertIn("The same finding in 3 places:", text)
        self.assertEqual(text.count("shows pictures 1, 2 and erases 1"), 1)
        for number in (1, 2, 3):
            self.assertIn(f"event {number} (EV{number})", text)

    def test_the_lint_reads_without_changing_the_data(self):
        files = {"Map001.json": game_map([page([show(1), show(2), erase(1)])])}
        import copy
        before = copy.deepcopy(files)
        run(files)
        self.assertEqual(files, before)


if __name__ == "__main__":
    unittest.main()
