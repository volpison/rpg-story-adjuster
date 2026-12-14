import gc
import unittest

from rpg_story_adjuster.speed import without_gc


class WithoutGcTests(unittest.TestCase):
    def setUp(self):
        self.was_on = gc.isenabled()
        gc.enable()

    def tearDown(self):
        gc.enable() if self.was_on else gc.disable()

    def test_it_is_off_inside_and_on_again_after(self):
        seen = []
        without_gc(lambda: seen.append(gc.isenabled()))()
        self.assertEqual(seen, [False])
        self.assertTrue(gc.isenabled())

    def test_it_is_on_again_after_an_error(self):
        def boom():
            raise ValueError("x")
        with self.assertRaises(ValueError):
            without_gc(boom)()
        self.assertTrue(gc.isenabled())

    def test_it_leaves_it_as_it_found_it_so_calls_can_nest(self):
        inner = without_gc(lambda: gc.isenabled())
        outer = without_gc(lambda: (inner(), gc.isenabled()))
        self.assertEqual(outer(), (False, False))
        self.assertTrue(gc.isenabled())
        gc.disable()
        without_gc(lambda: None)()
        self.assertFalse(gc.isenabled())                       # it was off before: it stays off

    def test_the_arguments_and_the_result_pass_through(self):
        self.assertEqual(without_gc(lambda a, b=0: a + b)(1, b=2), 3)

    def test_the_heavy_entry_points_are_wrapped(self):
        from rpg_story_adjuster import apply, plan, project, scan
        for function in (project.read_parts, scan.scan, plan.make_plan, apply._run):
            self.assertTrue(hasattr(function, "__wrapped__"), function)


if __name__ == "__main__":
    unittest.main()
