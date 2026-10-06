"""Exercise actual rendered control callbacks, not just helper functions."""
import time
import unittest
import ipywidgets
import solara
import app


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        app.playing.value = False
        app.reset_model()
        self.box, self.rc = solara.render(app.Page(), handle_error=False)

    def tearDown(self):
        app.playing.value = False
        self.rc.close()

    def click(self, label):
        self.rc.find(ipywidgets.Button, description=label).widget.click()

    def test_step_batches_reset(self):
        start = app.model_state.value.minute_of_day
        self.click('Step')
        self.assertEqual(app.model_state.value.minute_of_day, start+1)
        self.click('Run 10')
        self.assertEqual(app.model_state.value.minute_of_day, start+11)
        self.click('Run 50')
        self.assertEqual(app.model_state.value.minute_of_day, start+61)
        self.click('Reset')
        self.assertEqual(app.model_state.value.minute_of_day, start)

    def test_play_pause(self):
        start = app.model_state.value.minute_of_day
        self.click('Play')
        deadline = time.monotonic()+5
        while app.model_state.value.minute_of_day == start and time.monotonic()<deadline:
            time.sleep(0.02)
        self.assertGreater(app.model_state.value.minute_of_day, start)
        self.assertTrue(self.rc.find(ipywidgets.Button, description='Step').widget.disabled)
        self.click('Pause')
        time.sleep(0.2)
        paused = app.model_state.value.minute_of_day
        time.sleep(0.8)
        self.assertEqual(app.model_state.value.minute_of_day, paused)


if __name__ == '__main__':
    unittest.main()
