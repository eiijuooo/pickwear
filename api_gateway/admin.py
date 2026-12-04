"""Admin routing delegates through the gateway's normal response/trace contract."""
import hmac
import os
from pathlib import Path
from pydantic import ValidationError
from common.admin_schema import PreviewRequest,CompareRequest
from common.ai_gateway import public_configuration
from api_gateway.onboarding import analyze
from api_gateway.admin_catalog import flagged_page
from api_gateway.transport import DependencyUnavailable,InternalRejected
from common.ai_gateway import configuration
from common.redis_state import StateUnavailable
from api_gateway.service import GatewayError
from api_gateway import admin_metrics
from api_gateway.admin_reports import report

ROOT=Path(__file__).resolve().parents[1]


def authorized(provided,expected):
    return bool(expected and expected.strip() and provided) and hmac.compare_digest(provided.encode(),expected.encode())


async def handle(service,request,path):
    if not authorized(request.headers.get('X-Admin-Token'),configuration().get('ADMIN_TOKEN')):
        raise GatewayError(401,'admin_token_required')
    work=request.state.work
    if request.method=='POST':
        try:
            raw=await request.json()
            if path=='recommend-preview':
                payload=PreviewRequest.model_validate(raw).model_dump()
                try:return await service.internal('rec','/admin-preview',payload,work)
                except InternalRejected as error:raise GatewayError(error.status,error.reason) from None
                except DependencyUnavailable:
                    work.degraded.add('rec');raise GatewayError(503,'preview_unavailable') from None
            if path=='onboarding-compare':
                payload=CompareRequest.model_validate(raw).model_dump()
                result=await work.step('onboarding_compare','규칙·최종 비교','rule',lambda:analyze(payload,service.registry,details=True,allow_ai=payload['allow_ai']))
                records=request.state.ai_policy.records
                result['ai']={'records':records,'provider_calls':sum(r.get('provider_calls',0) for r in records)}
                result['ai_status']=('failed_fallback' if result['ai_fallback'] else 'cache' if any(r.get('status')=='cache' for r in records) else 'executed' if result['source']=='rule+ai' else 'skipped')
                if result['ai_fallback']:
                    work.degraded.add('ai');work.pipe.trace[-1].update(status='fallback',source='fallback',note=result['ai_fallback'])
                return result
            raise GatewayError(404,'route_not_found')
        except (ValidationError,ValueError):raise GatewayError(422,'invalid_admin_request') from None
    if path=='catalog/flagged':
        try:return await work.step('flagged','검토 필요 페이지','store',lambda:flagged_page(service.admin_catalog,int(request.query_params.get('page','1'))))
        except ValueError:raise GatewayError(422,'invalid_page') from None
    if path.startswith('reports/'):
        try:
            result=await work.step('report','완료 평가 리포트','store',lambda:report(
                Path(os.environ.get('EVAL_REPORTS_DIR',ROOT/'evaluation/reports')),path.split('/',1)[1]))
            return {**result,'same_catalog':result['report_catalog_version']==service.catalog.version}
        except FileNotFoundError:raise GatewayError(404,'평가를 먼저 실행하세요') from None
    if path=='catalog':
        return await work.step('catalog','발행 카탈로그 집계','store',lambda:{k:v for k,v in service.admin_catalog.items() if not k.startswith("_")})
    calls={'stats':admin_metrics.stats,'events/recent':admin_metrics.recent,
           'bandit/top':admin_metrics.bandit_top,'ct':admin_metrics.ct_status}
    if path not in calls:raise GatewayError(404,'route_not_found')
    try:
        result=await work.step('admin_'+path,'운영 관측','store',lambda:calls[path](service.state))
        if path=='bandit/top':
            for name in ('by_impressions','by_clicks'):
                for row in result[name]:
                    item=service.catalog.items.get(row['item_id'])
                    row.update(catalog_status='service' if item else 'not_in_service_catalog',
                               name=item.get('name') if item else None,price=item.get('price') if item else None,
                               image_url=f"/api/images/{row['item_id']}?size=thumb" if item else None)
        if path=='stats':
            result['ai_modes']={'gateway':{'status':'observed',**public_configuration()}}
            try:
                response=await service.client.client.get(service.search_url+'/health',timeout=1)
                body=response.json()
                if response.status_code!=200 or body.get('catalog_version')!=service.catalog.version:raise ValueError()
                result['ai_modes']['search']={'status':'observed',**body.get('ai_configuration',{})}
            except Exception:result['ai_modes']['search']={'status':'unconfirmed','ai_disabled':None}
        return result
    except (StateUnavailable,ValueError):
        work.degraded.add('redis');raise GatewayError(503,'observation_unavailable',{'value':None,'status':'unconfirmed'}) from None
