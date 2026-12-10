"""Atomic limits for real provider attempts; cached responses do not reserve."""
from datetime import datetime, timedelta, timezone
import hashlib
import re
from uuid import UUID

MEMBER_DAILY_DEFAULT = 1000
SERVICE_DAILY_DEFAULT = 5000
SHARED_DAILY_DEFAULT = 2000
COUNTER_TTL = 2 * 24 * 60 * 60
MAX_CONFIG_LIMIT = 10000000
MAX_DEMO_MEMBERS = 100
PHOTO_KEYS = ('AI_PHOTO_MEMBER_DAILY_LIMIT', 'AI_PHOTO_SERVICE_DAILY_LIMIT',
              'AI_PHOTO_DEMO_MEMBER_IDS', 'AI_PHOTO_DEMO_UNTIL')
SCOPES = ('request', 'service_daily', 'run', 'photo_member_daily', 'photo_service_daily')

RESERVE_LUA = """
-- pickwear-ai-reservation-v2; preserve all pre-existing counter keys.
local blocked={0}
local run=tonumber(ARGV[5])
local photo=tonumber(ARGV[8])
local function full(key,limit)
 return tonumber(redis.call('GET',key) or '0')>=tonumber(limit)
end
if full(KEYS[1],ARGV[1]) then table.insert(blocked,1) end
if full(KEYS[2],ARGV[2]) then table.insert(blocked,2) end
if run==1 and full(KEYS[4],ARGV[4]) then table.insert(blocked,3) end
local member=4+run
if photo==1 then
 if tonumber(ARGV[9])==0 and full(KEYS[member],ARGV[6]) then table.insert(blocked,4) end
 if full(KEYS[member+1],ARGV[7]) then table.insert(blocked,5) end
end
if #blocked>1 then return blocked end
for i,key in ipairs(KEYS) do
 redis.call('INCR',key)
 if i==1 or i==2 or (photo==1 and i>=member) then redis.call('EXPIRE',key,ARGV[3]) end
end
return {1}
"""


class LimitConfigurationError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc)


def integer(config, key, default):
    value = config.get(key, str(default))
    if not isinstance(value, (int, str)) or not re.fullmatch(r'\d+', str(value)):
        raise LimitConfigurationError('ai_limit_configuration_invalid')
    result = int(value)
    if result > MAX_CONFIG_LIMIT:
        raise LimitConfigurationError('ai_limit_configuration_invalid')
    return result


def photo_settings(config, instant):
    member = integer(config, PHOTO_KEYS[0], MEMBER_DAILY_DEFAULT)
    service = integer(config, PHOTO_KEYS[1], SERVICE_DAILY_DEFAULT)
    text = config.get(PHOTO_KEYS[2], '')
    if not isinstance(text, str):
        raise LimitConfigurationError('ai_limit_configuration_invalid')
    ids = [value.strip() for value in text.split(',')] if text.strip() else []
    try:
        if len(ids) > MAX_DEMO_MEMBERS or any(str(UUID(value)) != value for value in ids):
            raise ValueError()
        expiry = config.get(PHOTO_KEYS[3], '')
        until = datetime.fromisoformat(expiry.replace('Z', '+00:00')) if expiry else None
        if (ids and until is None) or (until and until.utcoffset() is None):
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise LimitConfigurationError('ai_limit_configuration_invalid') from None
    return member, service, frozenset(ids) if until and instant < until else frozenset()


def reserve(state, policy, config, point, kind, record):
    instant = now()
    day = instant.strftime('%Y%m%d')
    reset = (instant + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    run = config.get('AI_RUN_ID')
    run_kind = 'embedding' if point == 'A3' else 'generation'
    shared = integer(config, 'AI_DAILY_LIMIT', SHARED_DAILY_DEFAULT)
    run_limit = integer(config, 'AI_RUN_' + run_kind.upper() + '_LIMIT', 0) if run else 0
    keys = [f'ai:request:{policy.request_id}:calls', f'ai:daily:{day}', f'metrics:ai_calls:{point}']
    if run:
        keys.append(f'ai:run:{run}:{run_kind}')
    photo = kind == 'embed_image'
    member_limit, service_limit, exempt = 0, 0, False
    if photo:
        member_limit, service_limit, demos = photo_settings(config, instant)
        # member_id is set only from a verified session / signed private hop.
        member = policy.member_id
        exempt = bool(member and member in demos)
        subject = hashlib.sha256((member or 'anonymous').encode()).hexdigest()
        keys += [f'ai:photo:daily:{day}:member:{subject}', f'ai:photo:daily:{day}:service']
    args = [policy.max_calls, shared, COUNTER_TTL, run_limit, int(bool(run)),
            member_limit, service_limit, int(photo), int(exempt)]
    result = state.eval(RESERVE_LUA, keys, args)
    # Old test adapters may still expose the old boolean reservation contract.
    values = result if isinstance(result, (list, tuple)) else [int(result)]
    if values[0] == 1:
        return keys
    scopes = [SCOPES[int(value)-1] for value in values[1:]] or ['unknown']
    scopes = [('run_' + run_kind) if value == 'run' else value for value in scopes]
    blockers = [{'scope': value, 'reset_at': reset if value.endswith('_daily') else None}
                for value in scopes]
    record.update(limit_scope=scopes[0] if len(scopes) == 1 else 'multiple',
                  limit_blockers=blockers, reset_at=reset if all(x['reset_at'] for x in blockers) else None,
                  daily_basis='UTC')
    return None


def public_limits(records, kind):
    rows = [row for row in records if row.get('kind') == kind and row.get('limit_scope')]
    if not rows:
        return None
    return {key: rows[-1].get(key) for key in ('limit_scope', 'limit_blockers', 'reset_at', 'daily_basis')}
