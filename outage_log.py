"""Outage history for Ting Power: how long the last outage lasted, outages this month, days since, longest in 30 days,
plus the extra alerts (long outage, flicker, Ting cannot be read). The power out / power back messages themselves
come from phone_alerts.py (the Home Power node); this file only adds to them.
History is kept in persist/outage_log.json so a restart during an outage does not start a new one."""
import json
import logging
import os
import time

LOGGER = logging.getLogger('udi_interface')
TITLE = 'Ting Power'


def _path(ctl):
    return os.path.join(ctl.persist_dir, 'outage_log.json')


def _load(ctl):
    state = getattr(ctl, '_olog', None)
    if state is None:
        try:
            with open(_path(ctl), 'r', encoding='utf-8') as f:
                state = json.load(f)
        except Exception:
            state = {}
        ctl._olog = state
    return state


def _save(ctl, state):
    try:
        with open(_path(ctl), 'w', encoding='utf-8') as f:
            json.dump(state, f)
    except Exception as ex:
        LOGGER.warning('Ting: could not save the outage history: %s', ex)


def _hist(state):
    return [h for h in state.get('hist', []) if isinstance(h, list) and len(h) == 2]


def _num(p, key, default=None):
    try:
        v = float(str(p.get(key, '')).strip())
        return v if v > 0 else default
    except ValueError:
        return default


def skipped(p, name):
    return name in [x.strip().lower() for x in str(p.get('alert_skip', '')).split(',') if x.strip()]


def length(seconds):
    """'47 minutes' or '2 hours 5 minutes'."""
    mins = max(1, int(round(seconds / 60.0)))
    if mins < 60:
        return '%d minute%s' % (mins, '' if mins == 1 else 's')
    h, m = divmod(mins, 60)
    if h >= 48:
        return '%d days %d hours' % (h // 24, h % 24)
    return '%d hour%s%s' % (h, '' if h == 1 else 's', (' %d minute%s' % (m, '' if m == 1 else 's')) if m else '')


def stats(ctl, now=None):
    """(last length seconds or None, outages this month, days since last, outages 30 days, longest 30 days seconds)."""
    state = _load(ctl)
    hist = _hist(state)
    now = time.time() if now is None else now
    month = time.strftime('%Y-%m', time.localtime(now))
    this = sum(1 for s, e in hist if time.strftime('%Y-%m', time.localtime(s)) == month)
    last = hist[-1] if hist else None
    days = int((now - last[1]) // 86400) if last and not state.get('out') else 0
    recent = [h for h in hist if now - h[1] <= 30 * 86400]
    return ((last[1] - last[0]) if last else None, this, days if last else 9999, len(recent),
            max([e - s for s, e in recent] or [0]))


def fields(ctl, home):
    """Set Last Outage (GV5), Outages This Month (GV6), Days Since Last Outage (GV7), Longest Outage 30 Days (GV8)."""
    try:
        last, this, days, _n, longest = stats(ctl)
        home.setDriver('GV5', int(last // 60) if last else 0)
        home.setDriver('GV6', this)
        home.setDriver('GV7', min(days, 9999))
        home.setDriver('GV8', int(longest // 60))
    except Exception as ex:
        LOGGER.warning('Ting: could not set the outage fields: %s', ex)


def back_text(ctl):
    """Words for the power back message, or None when there is no fresh outage to talk about."""
    state = _load(ctl)
    hist = _hist(state)
    if not hist or state.get('out') or time.time() - hist[-1][1] > 1800:
        return None
    return 'Power is back on at home after %s.' % length(hist[-1][1] - hist[-1][0])


def _tell(ctl, p, title, words, name):
    """One extra alert on the phone and/or Alexa, unless alert_skip names it."""
    if skipped(p, name):
        return
    import phone_alerts
    import say_alerts
    p = phone_alerts.local(ctl, p)
    say_alerts.say(ctl, p, TITLE, '%s. %s' % (title, words))
    if phone_alerts.enabled(p):
        phone_alerts.send(ctl, title, words, p)


def update(ctl, p, out, age_minutes=0, now=None):
    """Call after every good Ting reading with out = Home Power says Power Out. Tracks the outage and the extra alerts."""
    state = _load(ctl)
    now = time.time() if now is None else now
    if bool(state.get('out')) == bool(out):
        if out:
            hours = _num(p, 'long_outage_hours')
            since = state.get('since') or now
            if hours and not state.get('long_sent') and now - since >= hours * 3600:
                state['long_sent'] = True
                _save(ctl, state)
                _tell(ctl, p, 'Power still out', 'Power at home has been out for %s.' % length(now - since), 'long outage')
        return
    state['out'] = bool(out)
    if out:
        state['since'] = now - max(0, age_minutes) * 60 if age_minutes else now
        state['long_sent'] = False
    since = None if out else state.pop('since', None)
    took = (now - since) if since else None
    if took is not None:
        state['hist'] = [h for h in _hist(state) + [[since, now]] if now - h[1] <= 90 * 86400][-300:]
    _save(ctl, state)
    if took is not None:
        count, short = _num(p, 'flicker_count'), _num(p, 'flicker_minutes', 5) * 60
        if count and took <= short:
            quick = [h for h in _hist(state) if now - h[1] <= 86400 and h[1] - h[0] <= short]
            if len(quick) >= count and now - state.get('flicker_at', 0) > 3600:
                state['flicker_at'] = now
                _save(ctl, state)
                _tell(ctl, p, 'Power is flickering', '%d short outages in the last 24 hours. The latest lasted %s.' % (
                    len(quick), length(took)), 'flicker')


def sensor(ctl, p, bad, now=None):
    """Ting cannot be read for sensor_hours (default 3): one message, and one when it can be read again."""
    state = _load(ctl)
    now = time.time() if now is None else now
    changed = False
    if bad:
        if 'bad_since' not in state:
            state['bad_since'] = now
            changed = True
        if not state.get('bad_sent') and now - state['bad_since'] >= (_num(p, 'sensor_hours', 3)) * 3600:
            state['bad_sent'] = True
            changed = True
            _save(ctl, state)
            _tell(ctl, p, 'Ting cannot be read', 'Ting Power has not been able to read the Ting sensors for %s.' % length(now - state['bad_since']), 'sensor trouble')
    elif 'bad_since' in state:
        state.pop('bad_since', None)
        changed = True
        if state.pop('bad_sent', None):
            _tell(ctl, p, 'Ting is readable again', 'Ting Power can read the Ting sensors again.', 'sensor trouble')
    if changed:
        _save(ctl, state)
