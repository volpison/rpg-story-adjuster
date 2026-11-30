import copy
import dataclasses
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.model import COMMANDS, ROUTE, Record, describe  # noqa: E402
from rpg_story_adjuster.walker import walk_file, walk_files  # noqa: E402
from tests.fixtures import command, project_data, route_step  # noqa: E402


def at(data, path):
    for step in path:
        data = data[step]
    return data


class MapTests(unittest.TestCase):
    def setUp(self):
        self.data = project_data()
        self.walk = walk_file("Map001.json", self.data["Map001.json"])

    def test_every_list_in_order(self):
        self.assertEqual([(l.kind, l.path) for l in self.walk.lists], [
            (COMMANDS, ("events", 1, "pages", 0, "list")),
            (ROUTE, ("events", 1, "pages", 0, "list", 2, "parameters", 1, "list")),
            (ROUTE, ("events", 1, "pages", 0, "moveRoute", "list")),
            (COMMANDS, ("events", 1, "pages", 1, "list")),
            (ROUTE, ("events", 1, "pages", 1, "moveRoute", "list")),
            (COMMANDS, ("events", 2, "pages", 0, "list")),
            (ROUTE, ("events", 2, "pages", 0, "moveRoute", "list")),
        ])
        self.assertEqual(self.walk.problems, ())

    def test_labels_are_for_people(self):
        labels = [l.label for l in self.walk.lists]
        self.assertEqual(labels[0], "Map001.json · event 1 (Innkeeper) · page 1")
        self.assertEqual(labels[1], "Map001.json · event 1 (Innkeeper) · page 1 · command 3 (movement route)")
        self.assertEqual(labels[2], "Map001.json · event 1 (Innkeeper) · page 1 (autonomous movement)")
        self.assertEqual(labels[5], "Map001.json · event 3 · page 1")

    def test_a_record_is_the_command_as_the_file_has_it(self):
        first = self.walk.lists[0].records[0]
        self.assertEqual(first, Record(111, 0, [1, 4, 0, 10, 1], 0, ("events", 1, "pages", 0, "list", 0)))
        self.assertEqual(describe(self.walk.lists[0].label, first),
                         "Map001.json · event 1 (Innkeeper) · page 1 · command 1")

    def test_every_record_path_points_at_its_own_command(self):
        for command_list in walk_files(self.data).lists:
            data = self.data[command_list.file]
            for record in command_list.records:
                entry = at(data, record.path)
                self.assertEqual(entry["code"], record.code)
                self.assertEqual(entry.get("parameters"), record.parameters)
            self.assertEqual(len(at(data, command_list.path)), len(command_list.records))

    def test_the_505_lines_are_ordinary_records_and_the_route_is_walked_from_the_205(self):
        codes = [r.code for r in self.walk.lists[0].records]
        self.assertEqual(codes, [111, 122, 205, 505, 505, 0, 412, 0])
        self.assertEqual([r.code for r in self.walk.lists[1].records], [1, 29, 0])

    def test_route_steps_have_no_indent_and_may_have_no_parameters(self):
        steps = self.walk.lists[1].records
        self.assertEqual([(r.indent, r.parameters, r.params) for r in steps],
                         [(None, None, []), (None, [3], [3]), (None, None, [])])

    def test_the_null_in_position_zero_and_event_ids(self):
        ids = {l.label.split(" · ")[1] for l in self.walk.lists}
        self.assertEqual(ids, {"event 1 (Innkeeper)", "event 3"})

    def test_records_are_frozen(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            self.walk.lists[0].records[0].code = 1

    def test_records_helper_walks_all(self):
        self.assertEqual(sum(1 for _ in self.walk.records()), sum(len(l.records) for l in self.walk.lists))

    def test_a_map_without_events_is_empty(self):
        self.assertEqual(walk_file("Map002.json", {"events": []}).lists, ())
        self.assertEqual(walk_file("Map002.json", {"width": 1}).lists, ())


class OtherFilesTests(unittest.TestCase):
    def test_common_events(self):
        w = walk_file("CommonEvents.json", project_data()["CommonEvents.json"])
        self.assertEqual([(l.path, l.label) for l in w.lists],
                         [((1, "list"), "CommonEvents.json · common event 1 (Heal)")])
        self.assertEqual(w.lists[0].records[0].code, 125)

    def test_troops(self):
        w = walk_file("Troops.json", project_data()["Troops.json"])
        self.assertEqual([(l.path, l.label) for l in w.lists],
                         [((1, "pages", 0, "list"), "Troops.json · troop 1 (Slimes) · page 1")])

    def test_other_files_are_not_event_files(self):
        self.assertEqual(walk_file("Actors.json", [None, {"id": 1}]).lists, ())
        self.assertEqual(walk_file("System.json", {}).lists, ())
        self.assertEqual(walk_file("Map001.json.bak", {}).lists, ())

    def test_several_files_in_name_order(self):
        w = walk_files(project_data())
        self.assertEqual([l.file for l in w.lists], ["CommonEvents.json"] + ["Map001.json"] * 7 + ["Troops.json"])


class MalformedTests(unittest.TestCase):
    """A broken entry is reported and skipped; everything else is still read."""

    def map_with(self, **page_changes):
        data = copy.deepcopy(project_data()["Map001.json"])
        data["events"][1]["pages"][0].update(page_changes)
        return walk_file("Map001.json", data)

    def messages(self, walk):
        return [str(p) for p in walk.problems]

    def test_files_that_are_not_the_right_kind(self):
        for name, data in (("Map001.json", []), ("Map001.json", "x"), ("CommonEvents.json", {}),
                           ("Troops.json", 5)):
            with self.subTest(name=name, data=data):
                w = walk_file(name, data)
                self.assertEqual(w.lists, ())
                self.assertEqual(len(w.problems), 1)
                self.assertIn("nothing was read", str(w.problems[0]))

    def test_an_entry_that_is_not_a_command(self):
        w = self.map_with(list=[command(121, [1, 1, 0]), 5, command(0, [])])
        self.assertEqual([r.code for r in w.lists[0].records], [121, 0])
        self.assertEqual([r.index for r in w.lists[0].records], [0, 2])           # positions stay true
        self.assertEqual(self.messages(w), ["Map001.json at events/1/pages/0/list/1: is not a command, so it was skipped"])

    def test_a_command_without_a_whole_number_code(self):
        for bad in ({"indent": 0, "parameters": []}, {"code": "121", "indent": 0, "parameters": []},
                    {"code": True, "indent": 0, "parameters": []}, {"code": 1.0, "indent": 0, "parameters": []}):
            with self.subTest(bad=bad):
                w = self.map_with(list=[bad, command(0, [])])
                self.assertEqual([r.code for r in w.lists[0].records], [0])
                self.assertIn("no whole-number code", self.messages(w)[0])

    def test_a_command_without_indent_or_parameters(self):
        w = self.map_with(list=[{"code": 121, "parameters": [1, 1, 0]}, {"code": 121, "indent": 0}, command(0, [])])
        self.assertEqual([r.code for r in w.lists[0].records], [0])
        self.assertEqual(len(w.problems), 2)

    def test_parameters_that_are_not_a_list(self):
        w = self.map_with(list=[{"code": 121, "indent": 0, "parameters": "x"}, command(0, [])])
        self.assertIn("parameters that are not a list", self.messages(w)[0])

    def test_a_list_that_is_not_a_list(self):
        w = self.map_with(list={"code": 0})
        self.assertIn("is not a list, so its commands were not read", self.messages(w)[0])
        self.assertEqual(len([l for l in w.lists if l.kind == COMMANDS]), 2)      # the other pages are read

    def test_a_page_without_a_list_and_pages_that_are_not_pages(self):
        data = copy.deepcopy(project_data()["Map001.json"])
        del data["events"][1]["pages"][0]["list"]
        data["events"][1]["pages"][1] = 7
        w = walk_file("Map001.json", data)
        self.assertEqual(len(w.problems), 2)
        self.assertEqual(len([l for l in w.lists if l.kind == COMMANDS]), 1)      # event 3 still read

    def test_an_event_that_is_not_an_event_and_pages_that_are_not_a_list(self):
        data = copy.deepcopy(project_data()["Map001.json"])
        data["events"][1] = "x"
        data["events"][2]["pages"] = {}
        w = walk_file("Map001.json", data)
        self.assertEqual(w.lists, ())
        self.assertEqual(len(w.problems), 2)

    def test_a_movement_route_command_without_a_route(self):
        for params in ([-1], [-1, 5], [-1, {"repeat": False}]):
            with self.subTest(params=params):
                w = self.map_with(list=[command(205, params), command(0, [])])
                self.assertEqual([l for l in w.lists if l.kind == ROUTE and "(movement route)" in l.label], [])
                self.assertEqual(len(w.problems), 1)
                self.assertEqual([r.code for r in w.lists[0].records], [205, 0])   # the command itself is kept

    def test_a_broken_route_step_is_reported_in_the_route(self):
        route = {"list": [route_step(1), 5, {"code": 0}]}
        w = self.map_with(list=[command(205, [0, route]), command(0, [])])
        steps = [l for l in w.lists if l.label.endswith("(movement route)")][0]
        self.assertEqual([r.code for r in steps.records], [1, 0])
        self.assertEqual(len(w.problems), 1)

    def test_problems_name_the_file_and_the_place(self):
        w = walk_file("CommonEvents.json", [None, {"id": 1, "list": [3]}, {"id": 2}])
        self.assertEqual(self.messages(w), ["CommonEvents.json at 1/list/0: is not a command, so it was skipped",
                                            "CommonEvents.json at 2: has no command list, so nothing was read"])

    def test_walking_never_changes_the_data(self):
        data = project_data()
        before = copy.deepcopy(data)
        walk_files(data)
        self.assertEqual(data, before)




class SlotTests(unittest.TestCase):
    """IDs outside command lists: page conditions, troop switches, common event triggers, enemy actions."""

    def conditions(self, **fields):
        base = {"actorId": 1, "actorValid": False, "itemId": 1, "itemValid": False, "selfSwitchCh": "A",
                "selfSwitchValid": False, "switch1Id": 1, "switch1Valid": False, "switch2Id": 1,
                "switch2Valid": False, "variableId": 1, "variableValid": False, "variableValue": 0}
        base.update(fields)
        return base

    def map_with(self, conditions):
        page = {"conditions": conditions, "list": []}
        return {"Map001.json": {"events": [None, {"id": 1, "name": "E", "pages": [page]}]}}

    def test_only_conditions_that_are_switched_on_are_slots(self):
        w = walk_files(self.map_with(self.conditions(switch1Valid=True, switch1Id=7, variableValid=True,
                                                     variableId=3, variableValue=2)))
        self.assertEqual([(s.kind, s.number, s.what, s.path[-1]) for s in w.slots],
                         [("switch", 7, "page condition (switch 1)", "switch1Id"),
                          ("variable", 3, "page condition (variable is at least a value)", "variableId")])
        self.assertEqual(w.slots[0].path, ("events", 1, "pages", 0, "conditions", "switch1Id"))

    def test_a_leftover_id_of_a_condition_that_is_off_is_not_a_slot(self):
        self.assertEqual(walk_files(self.map_with(self.conditions(switch1Id=7, switch2Id=8))).slots, ())

    def test_the_item_actor_and_self_switch_conditions_are_not_switches(self):
        w = walk_files(self.map_with(self.conditions(actorValid=True, actorId=5, itemValid=True, itemId=6,
                                                     selfSwitchValid=True)))
        self.assertEqual(w.slots, ())

    def test_a_troop_page_switch(self):
        troops = [None, {"id": 1, "name": "T", "members": [], "pages": [
            {"conditions": {"switchValid": True, "switchId": 9, "turnValid": True, "turnA": 2}, "list": [],
             "span": 0}]}]
        w = walk_files({"Troops.json": troops})
        self.assertEqual([(s.kind, s.number, s.path) for s in w.slots],
                         [("switch", 9, (1, "pages", 0, "conditions", "switchId"))])

    def test_a_common_event_trigger_switch_only_for_autorun_and_parallel(self):
        ces = [None] + [{"id": n + 1, "name": "", "trigger": n, "switchId": 4, "list": []} for n in (0, 1, 2)]
        w = walk_files({"CommonEvents.json": ces})
        self.assertEqual([(s.number, s.what, s.path) for s in w.slots],
                         [(4, "common event trigger (autorun)", (2, "switchId")),
                          (4, "common event trigger (parallel)", (3, "switchId"))])

    def test_an_enemy_action_switch_only_for_the_switch_condition_type(self):
        actions = [{"conditionType": t, "conditionParam1": 5, "conditionParam2": 0, "rating": 5, "skillId": 1}
                   for t in (0, 1, 2, 3, 4, 5, 6)]
        w = walk_files({"Enemies.json": [None, {"id": 2, "name": "Bat", "actions": actions}]})
        self.assertEqual([(s.number, s.path) for s in w.slots], [(5, (1, "actions", 6, "conditionParam1"))])
        self.assertIn("enemy 2 (Bat) · action 7", w.slots[0].label)

    def test_odd_shapes_are_problems_not_crashes(self):
        w = walk_files({**self.map_with("nope"),
                        "CommonEvents.json": [None, {"id": 1, "trigger": 1, "switchId": "x", "list": []}],
                        "Enemies.json": [None, {"id": 1, "actions": "x"}]})
        self.assertEqual(w.slots, ())
        self.assertEqual(len(w.problems), 3)

    def test_an_unhashable_trigger_does_not_stop_the_walk(self):
        for bad in ([], {}, "1", 1.0, True):
            ces = [None, {"id": 1, "trigger": bad, "switchId": 4, "list": [command(0, [])]}]
            w = walk_files({"CommonEvents.json": ces})
            self.assertEqual(len(w.lists), 1, repr(bad))              # the commands are still read
            self.assertEqual(w.slots, (), repr(bad))
            self.assertEqual(len(w.problems), 1, repr(bad))

    def test_a_malformed_action_is_reported_and_the_others_are_still_read(self):
        actions = [42, {"conditionType": 6, "conditionParam1": 7}]
        w = walk_files({"Enemies.json": [None, {"id": 1, "actions": actions}]})
        self.assertEqual([s.number for s in w.slots], [7])
        self.assertEqual([p.path for p in w.problems], [(1, "actions", 0)])


if __name__ == "__main__":
    unittest.main()
