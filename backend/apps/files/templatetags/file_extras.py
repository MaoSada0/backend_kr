from django import template

register = template.Library()


@register.filter
def filesize(value):
    size = float(value)
    for unit in ['Б', 'КБ', 'МБ', 'ГБ']:
        if size < 1024:
            return f'{size:.1f} {unit}'
        size /= 1024
    return f'{size:.1f} ТБ'


@register.filter
def file_ext(value):
    parts = str(value).split('.')
    if len(parts) > 1:
        return parts[-1][:4].upper()
    return 'FILE'


@register.filter
def quota_color(percent):
    if percent >= 90:
        return '#EF4444'
    if percent >= 70:
        return '#F59E0B'
    return '#22C55E'


@register.filter
def mime_color(value):
    if not value:
        return '#94A3B8'
    if value.startswith('image/'):
        return '#8B5CF6'
    if value.startswith('video/'):
        return '#EC4899'
    if value.startswith('audio/'):
        return '#F59E0B'
    if value == 'application/pdf':
        return '#EF4444'
    if 'word' in value or 'document' in value:
        return '#3B82F6'
    if 'sheet' in value or 'excel' in value:
        return '#22C55E'
    if 'presentation' in value or 'powerpoint' in value:
        return '#F97316'
    if 'zip' in value or 'archive' in value or 'tar' in value:
        return '#78716C'
    if value.startswith('text/'):
        return '#06B6D4'
    return '#64748B'
