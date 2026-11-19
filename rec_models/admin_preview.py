"""Bounded process-local comparison snapshots. Never write user/bandit state."""
from datetime import datetime,timezone
from threading import Lock
from uuid import uuid4
import hashlib,json
from time import perf_counter
from common.schema import RecommendRequest
from rec_models.profile import prepare
from rec_models.rerank_bridge import seed_for

MAX_SESSIONS=64
class PreviewError(ValueError):pass
class PreviewSessions:
    def __init__(self):self.sessions={};self.lock=Lock()
    def execute(self,service,request):
        started=perf_counter();timing={}
        with self.lock:
            timing['lock_wait_ms']=(perf_counter()-started)*1000
            saved=self.sessions.get(request.preview_id)
            if request.snapshot_id and not request.refresh_snapshot and (not saved or saved[0]['snapshot_id']!=request.snapshot_id):
                raise PreviewError('snapshot_missing_or_changed_refresh_explicitly')
            if saved is None or request.refresh_snapshot:
                if saved is None and len(self.sessions)>=MAX_SESSIONS:
                    raise PreviewError('preview_capacity_reached')
                capture=perf_counter()
                snapshot=service.bandit.snapshot_catalog(list(service.catalog.items))
                timing['snapshot_read_ms']=(perf_counter()-capture)*1000
                timing['snapshot_detail']=dict(snapshot.timing)
                meta={'snapshot_id':uuid4().hex,'observed_at':datetime.now(timezone.utc).isoformat(),
                      'catalog_version':service.catalog.version,'available':snapshot.available,
                      'sha256':hashlib.sha256(json.dumps({'items':snapshot.items,'total':snapshot.total},sort_keys=True).encode()).hexdigest() if snapshot.available else None,
                      'scope':'all service catalog items; frozen until explicit refresh; process lifetime'}
                saved=(meta,snapshot);self.sessions[request.preview_id]=saved
            meta,snapshot=saved
        timing['snapshot_setup_ms']=(perf_counter()-started)*1000
        payload=request.model_dump(exclude={'preview_id','snapshot_id','refresh_snapshot'})
        parsed=RecommendRequest.model_validate({**payload,'user_id':request.preview_id,'record_impressions':False})
        result=service.recommend(parsed,snapshot_override=snapshot)
        for row in result['recommendations']:
            row.update(rank_score=row['raw_score'],final_score=row['score'])
        result['trace'][-1]['impressions_owner']='none_admin_preview'
        profile=prepare(parsed,service.catalog.registry)
        result.update(preview_id=request.preview_id,snapshot=meta,
                      comparison={'seed':str(seed_for(parsed,profile)),'derived_interest':profile['interest'],
                                  'input':payload,'note':'persona changes can change derived interest and therefore the existing seed formula'},
                      side_effects={'user_features':False,'pending':False,'recommend_cache':False,'impressions':False,'rewards':False})
        timing['total_ms']=(perf_counter()-started)*1000
        result['preview_timing']=timing
        return result
