"""Read-only project metrics and explicit planning estimates, not an invoice or cap."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
from pathlib import Path
from statistics import mean
from railway_control import cli,PROJECT,ENVIRONMENT,ROLES

BASE=Path(__file__).resolve().parents[1]/'tmp/railway-20261123/demo-final'
RAM_PER_GB_MINUTE=0.000231
CPU_PER_VCPU_MINUTE=0.000463
VOLUME_PER_GB_MINUTE=0.000003472222222
EGRESS_PER_GB=0.05


def read_role(role):
    body=json.loads(cli(['metrics','--service',role,'--project',PROJECT,'--environment',ENVIRONMENT,
        '--since','1h','--json','--raw','--cpu','--memory']))
    with (BASE/('cost-raw-'+role+'.json')).open('x',encoding='utf-8')as f:json.dump(body,f,indent=2)
    measurements=body['measurements']
    cpu=[r['value']for r in measurements.get('CPU_USAGE',[])if r.get('value') is not None]
    ram=[r['value']for r in measurements.get('MEMORY_USAGE_GB',[])if r.get('value') is not None]
    return {'role':role,'window':body['window'],'cpu_samples':len(cpu),'ram_samples':len(ram),
        'mean_vcpu':mean(cpu) if cpu else None,'mean_gb':mean(ram) if ram else None,
        'latest_vcpu':cpu[-1] if cpu else None,'latest_gb':ram[-1]if ram else None}


def main():
    with ThreadPoolExecutor(max_workers=3)as pool:rows=list(pool.map(read_role,ROLES))
    assert all(r['cpu_samples'] and r['ram_samples']for r in rows)
    gb=sum(r['mean_gb']for r in rows);cpu=sum(r['mean_vcpu']for r in rows)
    per_day=(gb*RAM_PER_GB_MINUTE+cpu*CPU_PER_VCPU_MINUTE)*1440
    now=datetime.now(timezone.utc)
    dec4=datetime.fromisoformat('2026-12-04T23:59:59+09:00')
    dec11=datetime.fromisoformat('2026-12-11T23:59:59+09:00')
    used=json.loads((BASE/'usage-after.json').read_text(encoding='utf-8'))
    result={'observed_at':now.isoformat(),'rates_source':'https://docs.railway.com/pricing/plans',
        'rates':{'ram_gb_minute':RAM_PER_GB_MINUTE,'cpu_vcpu_minute':CPU_PER_VCPU_MINUTE,'volume_gb_minute':VOLUME_PER_GB_MINUTE,'egress_gb':EGRESS_PER_GB},
        'rows':rows,'total_mean_gb':gb,'total_mean_vcpu':cpu,'compute_per_day':per_day,
        'observed_usage':used,'remaining_days_to_dec4_end':(dec4-now).total_seconds()/86400,
        'remaining_days_to_dec11_end':(dec11-now).total_seconds()/86400,
        'remaining_compute_dec4':per_day*(dec4-now).total_seconds()/86400,
        'remaining_compute_dec11':per_day*(dec11-now).total_seconds()/86400,
        'volume_35gb_full_capacity_per_day_upper':35*VOLUME_PER_GB_MINUTE*1440,
        'limits':'One-hour mean includes idle, verification and targeted config redeploy. Forecast is not guaranteed; egress/tax/FX/Gemini excluded. CLI volume sample is not trusted as restored-byte usage. Hobby minimum includes first $5, not an extra $5.'}
    with (BASE/'cost-estimate.json').open('x',encoding='utf-8')as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items()if k not in ('rows','observed_usage','rates')}))


if __name__=='__main__':main()
