from django.test import SimpleTestCase

from utils.notifications.active_devices import diff_active_devices, format_active_device_alert


class ActiveDeviceAlertTests(SimpleTestCase):
    def test_diff_reports_added_and_removed_devices(self):
        previous = {
            'a': {'label': '0.0.0.1 (old)'},
            'b': {'label': '0.0.0.2'},
        }
        current = {
            'b': {'label': '0.0.0.2'},
            'c': {'label': '0.0.0.3 (new)'},
        }
        added, removed = diff_active_devices(previous, current)
        self.assertEqual(added, ['c'])
        self.assertEqual(removed, ['a'])

    def test_alert_includes_counts_and_device_labels(self):
        previous = {'a': {'label': '0.0.0.1'}}
        current = {'b': {'label': '0.0.0.2 (site)'}}
        message = format_active_device_alert(previous, current, ['b'], ['a'])
        self.assertIn('Total: 1 (was 1)', message)
        self.assertIn('0.0.0.2 (site)', message)
        self.assertIn('0.0.0.1', message)
        self.assertIn('No longer active:', message)
