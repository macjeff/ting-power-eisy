"""Ting nodes and polling (Whisker Labs Ting sensors).

Unofficial cloud API, the same one the Ting phone app uses. Sign in is AWS Cognito SRP with the
app email and password (stdlib port of the MIT licensed ha-whisker-ting auth code by Aiden Mitchell).
Data used:
  GET /api/v1/Users/{id}                              devices, fire hazard status, frozen pipe flag
  GET /api/v1/Devices/{serial}/voltage?userId&localDate   today's voltage history (arrives hours late)
  GET /api/v1/Notifications/history/{id}              Ting's own notices, sent within about a minute:
      PowerOutage (just my house), CommunityPowerOutage (neighborhood), PowerRestored,
      PowerOrInternetRestored, CommunityPowerBrownout
A Ting is "out" while its newest outage notice has no restored notice after it.
Home power is "Out" only when EVERY Ting is out (two Tings on two phases): one out = One Phase Out.
"""
import base64
import binascii
import datetime
import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.request

import udi_interface

LOGGER = udi_interface.LOGGER

DEFAULTS = {
    'out_minutes': '12',
    'low_volts': '60',
    'api_base': 'https://api.wskr.io',
    'username': '',
    'password': '',
    'names': '',
    'outage_phone': '',
}

COGNITO_URL = 'https://cognito-idp.us-east-1.amazonaws.com/'
POOL_ID = 'us-east-1_trW4gH661'
CLIENT_ID = '4akjeqt9gtl8rgg1cksunipk9u'

N_HEX = ('FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD1' '29024E088A67CC74020BBEA63B139B22514A08798E3404DD'
         'EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245' 'E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED'
         'EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3D' 'C2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F'
         '83655D23DCA3AD961C62F356208552BB9ED529077096966D' '670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B'
         'E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9' 'DE2BCBF6955817183995497CEA956AE515D2261898FA0510'
         '15728E5A8AAAC42DAD33170D04507A33A85521ABDF1CBA64' 'ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7'
         'ABF5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6B' 'F12FFA06D98A0864D87602733EC86A64521F2B18177B200C'
         'BBE117577A615D6C770988C0BAD946E208E24FA074E5AB31' '43DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF')
G_HEX = '2'
INFO_BITS = bytearray('Caldera Derived Key', 'utf-8')
DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


class TingDevNode(udi_interface.Node):
    id = 'tingdev'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 25, 'name': 'Power'},
        {'driver': 'GV0', 'value': 0, 'uom': 72, 'name': 'Voltage'},
        {'driver': 'GV1', 'value': 0, 'uom': 45, 'name': 'Voltage Data Age'},
        {'driver': 'GV2', 'value': 0, 'uom': 25, 'name': 'Fire Hazard'},
        {'driver': 'GV3', 'value': 0, 'uom': 25, 'name': 'Frozen Pipe'},
        {'driver': 'GV4', 'value': 0, 'uom': 72, 'name': 'Lowest Today'},
        {'driver': 'GV5', 'value': 0, 'uom': 72, 'name': 'Highest Today'},
        {'driver': 'GV6', 'value': 0, 'uom': 25, 'name': 'Data Status'},
    ]


class HomePowerNode(udi_interface.Node):
    id = 'homepower'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 25, 'name': 'Home Power'},
        {'driver': 'GV0', 'value': 0, 'uom': 56, 'name': 'Tings Out'},
        {'driver': 'GV1', 'value': 0, 'uom': 56, 'name': 'Tings Total'},
        {'driver': 'GV2', 'value': 0, 'uom': 25, 'name': 'Outage Scope'},
        {'driver': 'GV3', 'value': 0, 'uom': 45, 'name': 'Outage Age'},
        {'driver': 'GV4', 'value': 0, 'uom': 25, 'name': 'Brownout'},
        {'driver': 'GV5', 'value': 0, 'uom': 45, 'name': 'Last Outage'},
        {'driver': 'GV6', 'value': 0, 'uom': 56, 'name': 'Outages This Month'},
        {'driver': 'GV7', 'value': 0, 'uom': 10, 'name': 'Days Since Last Outage'},
        {'driver': 'GV8', 'value': 0, 'uom': 45, 'name': 'Longest Outage 30 Days'},
    ]


class OutageLineNode(udi_interface.Node):
    id = 'outageline'
    drivers = [
        {'driver': 'ST', 'value': 1, 'uom': 25, 'name': 'Outage Line'},
    ]


# ---------------------------------------------------------------- Cognito SRP (stdlib)
def _sha(buf):
    v = hashlib.sha256(buf).hexdigest()
    return (64 - len(v)) * '0' + v


def _hexhash(h):
    return _sha(bytearray.fromhex(h))


def _h2l(h):
    return int(h, 16)


def _l2h(n):
    return '%x' % n


def _pad(x):
    s = _l2h(x) if not isinstance(x, str) else x
    if len(s) % 2 == 1:
        s = '0' + s
    elif s[0] in '89ABCDEFabcdef':
        s = '00' + s
    return s


# Built with type() because the plugin generator only accepts node classes
AuthError = type('AuthError', (Exception,), {})


def _cognito_post(target, payload):
    req = urllib.request.Request(COGNITO_URL, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/x-amz-json-1.1',
                                          'X-Amz-Target': 'AWSCognitoIdentityProviderService.' + target})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as ex:
        kind = ''
        try:
            kind = json.loads(ex.read().decode()).get('__type', '').split('#')[-1]
        except Exception:
            pass
        raise AuthError('Ting sign in refused (%s %s)' % (ex.code, kind))


def srp_login(username, password):
    big_n, g = _h2l(N_HEX), _h2l(G_HEX)
    k = _h2l(_hexhash('00' + N_HEX + '0' + G_HEX))
    a = _h2l(binascii.hexlify(os.urandom(128)).decode()) % big_n
    big_a = pow(g, a, big_n)
    first = _cognito_post('InitiateAuth', {'AuthFlow': 'USER_SRP_AUTH', 'ClientId': CLIENT_ID,
                                           'AuthParameters': {'USERNAME': username, 'SRP_A': _l2h(big_a)}})
    if first.get('ChallengeName') != 'PASSWORD_VERIFIER':
        raise AuthError('Ting sign in: unexpected challenge')
    ch = first['ChallengeParameters']
    uid = ch['USER_ID_FOR_SRP']
    pool = POOL_ID.split('_')[1]
    big_b = _h2l(ch['SRP_B'])
    u = _h2l(_hexhash(_pad(big_a) + _pad(big_b)))
    if u == 0:
        raise AuthError('Ting sign in: bad server value')
    x = _h2l(_hexhash(_pad(ch['SALT']) + _sha((pool + uid + ':' + password).encode('utf-8'))))
    s = pow(big_b - k * pow(g, x, big_n), a + u * x, big_n)
    prk = hmac.new(bytearray.fromhex(_pad(_l2h(u))), bytearray.fromhex(_pad(s)), hashlib.sha256).digest()
    hkdf = hmac.new(prk, INFO_BITS + bytearray(chr(1), 'utf-8'), hashlib.sha256).digest()[:16]
    now = datetime.datetime.now(datetime.timezone.utc)
    stamp = '%s %s %d %02d:%02d:%02d UTC %d' % (DAYS[now.weekday()], MONTHS[now.month - 1], now.day,
                                                now.hour, now.minute, now.second, now.year)
    block = base64.standard_b64decode(ch['SECRET_BLOCK'])
    msg = bytearray(pool, 'utf-8') + bytearray(uid, 'utf-8') + bytearray(block) + bytearray(stamp, 'utf-8')
    sig = base64.standard_b64encode(hmac.new(hkdf, msg, hashlib.sha256).digest()).decode()
    res = _cognito_post('RespondToAuthChallenge', {
        'ChallengeName': 'PASSWORD_VERIFIER', 'ClientId': CLIENT_ID,
        'ChallengeResponses': {'TIMESTAMP': stamp, 'USERNAME': ch.get('USERNAME', username),
                               'PASSWORD_CLAIM_SECRET_BLOCK': ch['SECRET_BLOCK'],
                               'PASSWORD_CLAIM_SIGNATURE': sig}})
    tok = res.get('AuthenticationResult')
    if not tok:
        raise AuthError('Ting sign in: no result')
    info = _cognito_post('GetUser', {'AccessToken': tok['AccessToken']})
    attrs = {a['Name']: a['Value'] for a in info.get('UserAttributes', []) if 'Name' in a}
    return {'access': tok['AccessToken'], 'refresh': tok.get('RefreshToken'),
            'expires': time.time() + int(tok.get('ExpiresIn', 3600)),
            'user_id': attrs.get('custom:user_id'), 'api_key': attrs.get('custom:api_key')}


def refresh_login(sess):
    res = _cognito_post('InitiateAuth', {'AuthFlow': 'REFRESH_TOKEN_AUTH', 'ClientId': CLIENT_ID,
                                         'AuthParameters': {'REFRESH_TOKEN': sess['refresh']}})
    tok = res.get('AuthenticationResult')
    if not tok:
        raise AuthError('Ting token refresh failed')
    sess['access'] = tok['AccessToken']
    sess['expires'] = time.time() + int(tok.get('ExpiresIn', 3600))
    if tok.get('RefreshToken'):
        sess['refresh'] = tok['RefreshToken']


def get_session(ctl, p):
    sess = getattr(ctl, '_ting_sess', None)
    if sess and sess['expires'] - time.time() > 300:
        return sess
    if sess and sess.get('refresh'):
        try:
            refresh_login(sess)
            return sess
        except Exception as ex:
            LOGGER.warning('Ting: token refresh failed, signing in again: %s', ex)
    if not p['username'] or not p['password']:
        raise AuthError('Enter your Ting app email and password in the plugin settings')
    sess = srp_login(p['username'], p['password'])
    if not sess.get('user_id') or not sess.get('api_key'):
        raise AuthError('Ting sign in worked but the account details were missing')
    ctl._ting_sess = sess
    return sess


def api_get(sess, base, path):
    req = urllib.request.Request(base + path, headers={
        'Authorization': 'Bearer ' + sess['access'], 'x-wl-api-key': sess['api_key'],
        'Accept': 'application/json', 'User-Agent': 'eisy-ting-plugin'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


# ---------------------------------------------------------------- helpers
def read_params(ctl):
    p = dict(DEFAULTS)
    for k, v in (getattr(ctl, '_params', None) or {}).items():
        if v is not None and str(v).strip() != '':
            p[k] = str(v).strip()
    return p


def _num(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def _parse_ts(txt):
    """ISO time with offset -> epoch seconds, or None."""
    try:
        t = str(txt).replace('Z', '+00:00')
        return datetime.datetime.fromisoformat(t).timestamp()
    except Exception:
        return None


def local_midnight_utc():
    lt = time.localtime()
    mid = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    return time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(mid))


def _node(ctl, address, cls, name, add):
    n = ctl.poly.getNode(address)
    if n is None and add:
        n = cls(ctl.poly, ctl.address, address, ctl.poly.getValidName(name))
        ctl.poly.addNode(n)
        n = ctl.poly.getNode(address) or n
    return n


def _set(node, driver, value):
    try:
        node.setDriver(driver, value)
    except Exception as ex:
        LOGGER.warning('Ting: could not set %s: %s', driver, ex)


def voltage_stats(sess, base, dev):
    """Today's voltage history (Ting uploads it hours late, so it is only for low/high/last known)."""
    serial = dev.get('serialNumber') or dev.get('serial')
    path = '/api/v1/Devices/%s/voltage?userId=%s&localDate=%s' % (serial, sess['user_id'], local_midnight_utc())
    data = api_get(sess, base, path)
    vals, last_t, last_v = [], None, 0.0
    for s in (data if isinstance(data, list) else []):
        if not isinstance(s, dict):
            continue
        v = _num(s.get('v'), None)
        t = _parse_ts(s.get('t'))
        if v is None or t is None:
            continue
        vals.append(v)
        if last_t is None or t > last_t:
            last_t, last_v = t, v
    if not vals:
        return None
    return {'last': last_v, 'low': min(vals), 'high': max(vals),
            'age': max(0, int((time.time() - last_t) / 60))}


def fire_flag(dev):
    fhs = dev.get('fireHazardStatus') or {}
    msg = str(fhs.get('message') or 'No Hazards Detected')
    if dev.get('isFire') or msg != 'No Hazards Detected':
        return 1
    return 0


OUT_TYPES = ('PowerOutage', 'CommunityPowerOutage')
BACK_TYPES = ('PowerRestored', 'PowerOrInternetRestored', 'PowerOutageAndRestored')
BROWN_TYPES = ('CommunityPowerBrownout', 'PowerBrownout')


def read_notices(sess, base):
    data = api_get(sess, base, '/api/v1/Notifications/history/%s' % sess['user_id'])
    if isinstance(data, dict):
        data = data.get('notifications') or data.get('items') or data.get('data') or []
    return [n for n in (data if isinstance(data, list) else []) if isinstance(n, dict)]


def outage_state(notes, serials):
    """Per Ting: newest unrestored outage notice (within 48 h). Returns (per_serial, scope, age_min, brownout)."""
    now = time.time()
    last_out, last_back, kind_out = {}, {}, {}
    brown = 0
    for n in notes:
        kind = n.get('eventType')
        t = _parse_ts(n.get('eventTimestampLocal') or n.get('eventTimestampUtc') or n.get('sentUtc')) or 0
        sn = str(n.get('serialNumber') or '')
        if kind in BROWN_TYPES and now - t < 7200:
            brown = 1
        if kind in OUT_TYPES and t > last_out.get(sn, 0):
            last_out[sn], kind_out[sn] = t, kind
        if kind in BACK_TYPES and t > last_back.get(sn, 0):
            last_back[sn] = t
    per = {}
    oldest = 0
    scope = 0
    for sn in serials:
        t_out = last_out.get(sn, 0)
        is_out = bool(t_out and t_out > last_back.get(sn, 0) and now - t_out < 172800)
        per[sn] = is_out
        if is_out:
            oldest = max(oldest, int((now - t_out) / 60))
            scope = max(scope, 2 if kind_out.get(sn) == 'CommunityPowerOutage' else 1)
    return per, scope, oldest, brown


def clean_name(dev, label):
    name = label or (dev.get('name') or dev.get('serialNumber') or 'Ting').strip()
    return ('Ting ' + name)[:30]


def _trouble(ctl, p, bad):
    """Ting cannot be read: counted for the sensor_hours alert (only when a login is set)."""
    if bad and not (p.get('username') and p.get('password')):
        return
    try:
        import outage_log
        outage_log.sensor(ctl, p, bad)
    except Exception as ex:
        LOGGER.warning('Ting: sensor alert failed: %s', ex)


def _outage_line(ctl, p, add_nodes):
    """outage_phone: a node named with the number so it shows in the node list."""
    number = re.sub(r'[^0-9A-Za-z+() .-]', '', str(p.get('outage_phone', ''))).strip()[:20]
    node = ctl.poly.getNode('outageline')
    if not number:
        if add_nodes and node is not None:
            ctl.poly.delNode('outageline')
        return
    name = ctl.poly.getValidName('Outage Line ' + number)
    if node is None and add_nodes:
        ctl.poly.addNode(OutageLineNode(ctl.poly, ctl.address, 'outageline', name))
    elif node is not None and add_nodes and number not in node.name:
        node.rename(name)


def poll(ctl, add_nodes=False):
    p = read_params(ctl)
    base = p['api_base'].rstrip('/')
    try:
        sess = get_session(ctl, p)
        user = api_get(sess, base, '/api/v1/Users/%s' % sess['user_id'])
        notes = read_notices(sess, base)
    except AuthError as ex:
        ctl.setDriver('ST', 0)
        ctl.poly.Notices['ting_login'] = str(ex)
        LOGGER.warning('Ting: %s', ex)
        _trouble(ctl, p, True)
        return
    except Exception as ex:
        ctl._ting_sess = None
        ctl.setDriver('ST', 0)
        _trouble(ctl, p, True)
        misses = getattr(ctl, '_ting_miss', 0) + 1
        ctl._ting_miss = misses
        LOGGER.warning('Ting: poll failed (%d): %s', misses, ex)
        if misses >= 3:
            ctl.poly.Notices['ting_feed'] = 'Ting cloud data is not reachable right now. The plugin keeps trying.'
        return
    ctl._ting_miss = 0
    _trouble(ctl, p, False)
    if not getattr(ctl, '_ting_fields_logged', False):
        ctl._ting_fields_logged = True
        try:
            devs = [d for d in (user.get('devices') or []) if isinstance(d, dict)]
            LOGGER.warning('Ting: device fields seen: %s', ', '.join(sorted({k for d in devs for k in d})))
        except Exception:
            pass
    for key in ('ting_login', 'ting_feed'):
        try:
            ctl.poly.Notices.delete(key)
        except Exception:
            pass
    devices = sorted([d for d in (user.get('devices') or []) if isinstance(d, dict) and d.get('serialNumber')],
                     key=lambda d: str(d.get('serialNumber')))
    names = [x.strip() for x in str(p.get('names', '')).split(',') if x.strip()]
    serials = [str(d['serialNumber']) for d in devices]
    per, scope, age, brown = outage_state(notes, serials)
    if not getattr(ctl, '_ting_map_logged', False):
        LOGGER.warning('Ting: panel names by serial ending: %s',
                       ', '.join('%s=%s' % (sn[-4:], names[i] if i < len(names) else '-') for i, sn in enumerate(serials)))
        ctl._ting_map_logged = True
    cache = getattr(ctl, '_ting_vt', None)
    if cache is None:
        cache = ctl._ting_vt = {}
    out_count = 0
    for i, dev in enumerate(devices):
        serial = str(dev['serialNumber'])
        addr = ('t' + re.sub(r'[^a-z0-9]', '', serial.lower()))[:14]
        label = names[i] if i < len(names) else ''
        node = _node(ctl, addr, TingDevNode, clean_name(dev, label), add_nodes)
        c = cache.get(serial)
        if not c or time.time() - c[0] > 300:
            try:
                c = (time.time(), voltage_stats(sess, base, dev))
                cache[serial] = c
            except Exception as ex:
                LOGGER.warning('Ting: voltage history read failed for %s: %s', serial[-4:], ex)
                c = c or (time.time(), None)
        vs = c[1]
        is_out = per.get(serial, False)
        if is_out:
            out_count += 1
        if node is not None:
            _set(node, 'ST', 1 if is_out else 0)
            if vs:
                _set(node, 'GV0', round(vs['last'], 1))
                _set(node, 'GV1', min(vs['age'], 100000))
                _set(node, 'GV6', 1 if vs['age'] >= 720 else 0)
                _set(node, 'GV4', round(vs['low'], 1))
                _set(node, 'GV5', round(vs['high'], 1))
            _set(node, 'GV2', fire_flag(dev))
            _set(node, 'GV3', 1 if dev.get('hasFrozenPipe') else 0)
    total = len(devices)
    home = _node(ctl, 'homepower', HomePowerNode, 'Home Power', add_nodes)
    if home is not None:
        state = 0
        if total and out_count >= total:
            state = 1
        elif out_count:
            state = 2
        _set(home, 'ST', state)
        _set(home, 'GV0', out_count)
        _set(home, 'GV1', total)
        _set(home, 'GV2', scope)
        _set(home, 'GV3', age)
        _set(home, 'GV4', brown)
        try:
            import outage_log
            outage_log.update(ctl, p, state == 1, age)
            outage_log.fields(ctl, home)
        except Exception as ex:
            LOGGER.warning('Ting: outage history failed: %s', ex)
    _outage_line(ctl, p, add_nodes)
    ctl.setDriver('ST', 1)
