from datetime import timedelta

from device.models import Device, RawData
from django.core.cache import cache
from django.utils import timezone

SNAPSHOT_CACHE_KEY = 'admin_active_devices_last_hour'
SNAPSHOT_CACHE_SECONDS = 7 * 24 * 60 * 60


def device_label(device):
    ip = (device.ip_address or '').strip()
    alias = (device.alias or device.name or '').strip()
    if ip and alias and alias != ip:
        return f'{ip} ({alias})'
    return ip or alias or str(device.id)


def devices_active_in_last_hour(now=None):
    now = now or timezone.now()
    cutoff = now - timedelta(hours=1)
    active = {}
    devices = Device.objects.all().only('id', 'ip_address', 'alias', 'name', 'active')
    for device in devices:
        if device.active is False:
            continue
        latest = (
            RawData.objects.filter(device_id=device.pk, data_arrival_time__gte=cutoff)
            .order_by('-data_arrival_time')
            .only('id', 'data_arrival_time')
            .first()
        )
        if latest is None:
            continue
        active[str(device.id)] = {
            'label': device_label(device),
            'last_seen': latest.data_arrival_time.isoformat(),
        }
    return active


def diff_active_devices(previous, current):
    previous = previous or {}
    added_ids = sorted(set(current) - set(previous), key=lambda device_id: current[device_id]['label'])
    removed_ids = sorted(set(previous) - set(current), key=lambda device_id: previous[device_id]['label'])
    return added_ids, removed_ids


def format_active_device_alert(previous, current, added_ids, removed_ids):
    lines = [
        'Active devices in the last hour changed.',
        f'Total: {len(current)} (was {len(previous)})',
    ]
    if added_ids:
        lines.append('')
        lines.append('New:')
        lines.extend(f"- {current[device_id]['label']}" for device_id in added_ids)
    if removed_ids:
        lines.append('')
        lines.append('No longer active:')
        lines.extend(f"- {previous[device_id]['label']}" for device_id in removed_ids)
    return '\n'.join(lines)


def check_hourly_active_devices(notify):
    current = devices_active_in_last_hour()
    previous = cache.get(SNAPSHOT_CACHE_KEY)
    cache.set(SNAPSHOT_CACHE_KEY, current, SNAPSHOT_CACHE_SECONDS)
    if previous is None:
        return {'bootstrapped': True, 'total': len(current), 'sent': 0}

    added_ids, removed_ids = diff_active_devices(previous, current)
    if not added_ids and not removed_ids:
        return {'bootstrapped': False, 'total': len(current), 'sent': 0, 'changed': False}

    message = format_active_device_alert(previous, current, added_ids, removed_ids)
    sent = notify(message)
    return {
        'bootstrapped': False,
        'total': len(current),
        'sent': sent,
        'changed': True,
        'added': len(added_ids),
        'removed': len(removed_ids),
    }
