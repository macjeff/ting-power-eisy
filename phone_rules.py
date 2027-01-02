"""Which node values are spoken on Alexa."""
TITLE = 'Ting Power'
# (nodedef, driver, label, bad values or 'count', words, good values)
RULES = [('homepower', 'ST', 'power', {1, 2}, {0: 'on', 1: 'is out', 2: 'out on one phase'}, {0}),
         ('tingdev', 'GV2', 'fire hazard', {1}, {0: 'clear', 1: 'detected'}, {0}),
         ('tingdev', 'GV3', 'frozen pipe', {1}, {0: 'no risk', 1: 'risk'}, {0}),
         ('homepower', 'GV4', 'brownout', {1}, {0: 'none', 1: 'detected'}, {0}),
         ('tingdev', 'GV6', 'sensor not reporting', {1}, {0: 'reporting', 1: 'for 12 hours or more'}, {0})]
PHRASE = {'sensor not reporting': {'any': 'sensor not reporting'}}


def _power_back(ctl):
    """'Power is back on at home after 47 minutes.' (None: the usual words are used.)"""
    import outage_log
    return outage_log.back_text(ctl)


BACK = {'power': _power_back}


def report(nodes, text, number):
    """The daily report: home power, and each Ting's lowest and highest voltage today."""
    home = {0: 'on', 1: 'out', 2: 'out on one phase'}
    parts = []
    for n in nodes:
        if n.id == 'homepower':
            parts.insert(0, 'Home power is %s' % home.get(number(n, 'ST'), 'unknown'))
        elif n.id == 'tingdev':
            low, high = number(n, 'GV4'), number(n, 'GV5')
            if low and high:
                parts.append('%s: lowest %d volts, highest %d volts' % (n.name, low, high))
            else:
                parts.append('%s: no voltage yet today' % n.name)
    if not parts:
        return ''
    try:
        import outage_log
        ctl = getattr(report, 'ctl', None)
        if ctl is not None:
            last, this, days, n30, longest = outage_log.stats(ctl)
            if n30:
                parts.append('%d outage%s in the last 30 days, the longest %s. The last one lasted %s, %s' % (
                    n30, '' if n30 == 1 else 's', outage_log.length(longest), outage_log.length(last),
                    'today' if days == 0 else '%d day%s ago' % (days, '' if days == 1 else 's')))
            else:
                parts.append('No outages in the last 30 days')
    except Exception:
        pass
    return 'Ting today. ' + '. '.join(parts)

