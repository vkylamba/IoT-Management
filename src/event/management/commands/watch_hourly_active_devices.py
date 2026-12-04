from django.core.management.base import BaseCommand

from utils.notifications.active_devices import check_hourly_active_devices
from utils.notifications.telegram import notify_admins


class Command(BaseCommand):
    help = 'Alert admins on Telegram when the set of devices active in the last hour changes.'

    def handle(self, *args, **options):
        result = check_hourly_active_devices(notify_admins)
        if result.get('bootstrapped'):
            self.stdout.write(f"Stored baseline of {result['total']} active devices. No alert sent.")
            return
        if not result.get('changed'):
            self.stdout.write(f"Active device set unchanged ({result['total']}).")
            return
        self.stdout.write(
            f"Active devices changed (+{result['added']} / -{result['removed']}). "
            f"Telegram messages sent: {result['sent']}."
        )
