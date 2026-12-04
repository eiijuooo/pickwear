"""Execution-only pacing; no change to the approved jobs, prompt or style rules."""
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
import json
import re
import time
from .checkpoint import RateLimiter,StopRun
from .paths import read,save

PILOT_SIZE=50
MIN_HTTP_RPM=15
MIN_INPUT_TPM=50000
BACKOFF_SECONDS=60
MAX_RATE_LIMIT_EVENTS=2


class PaidRateLimiter(RateLimiter):
    def __init__(self,rpm,tpm,path):
        super().__init__(rpm,tpm)
        self.path=path;self.resume_epoch=0;self.rate_events=[]
        if path.exists():
            previous=read(path)
            self.rpm=min(rpm,previous['rpm']);self.tpm=min(tpm,previous['tpm'])
            self.resume_epoch=previous['resume_epoch'];self.rate_events=previous['rate_events']
            if previous.get('stopped'):raise StopRun('repeated_or_daily_provider_limit_not_reset')

    def wait(self,tokens,stop):
        if tokens>self.tpm:raise StopRun('single_input_exceeds_tpm')
        while not stop.is_set():
            with self.lock:
                now=self.clock();self.events=[r for r in self.events if now-r[0]<BACKOFF_SECONDS]
                if time.time()>=self.resume_epoch and len(self.events)<self.rpm and sum(r[1] for r in self.events)+tokens<=self.tpm:
                    self.events.append((now,tokens));return True
            stop.wait(1)
        return False

    def rate_limited(self,headers,body,stop):
        now=time.time();delay=BACKOFF_SECONDS
        value=headers.get('retry-after','')
        try:delay=max(delay,float(value))
        except ValueError:
            try:delay=max(delay,parsedate_to_datetime(value).timestamp()-now)
            except (ValueError,TypeError,IndexError):pass
        try:
            details=json.loads(body).get('error',{}).get('details',[])
            for row in details:
                if row.get('@type','').endswith('RetryInfo'):
                    delay=max(delay,float(row.get('retryDelay','0s').rstrip('s')))
        except (ValueError,TypeError):pass
        daily=bool(re.search(r'per.?day|daily|\brpd\b',body,re.I))
        with self.lock:
            self.rpm=max(MIN_HTTP_RPM,self.rpm//2);self.tpm=max(MIN_INPUT_TPM,self.tpm//2)
            self.resume_epoch=max(self.resume_epoch,now+delay)
            self.rate_events.append({'at':datetime.now(timezone.utc).isoformat(),'wait_seconds':delay,
                'daily_limit_reported':daily,'next_unattempted_http_rpm':self.rpm,'failed_job_retry':False})
            halt=daily or len(self.rate_events)>=MAX_RATE_LIMIT_EVENTS
            save(self.path,{'rpm':self.rpm,'tpm':self.tpm,'resume_epoch':self.resume_epoch,
                'rate_events':self.rate_events,'stopped':halt})
        if halt:stop.set()


def gate_full_run(folder,plan_hash,queue_hash):
    path=folder/'pilot-review.json'
    if not path.exists():raise StopRun('first_50_review_required')
    review=read(path)
    if not (review.get('continue_within_existing_approval') is True and
            review.get('plan_sha256')==plan_hash and review.get('queue_sha256')==queue_hash):
        raise StopRun('pilot_review_mismatch_or_stop')
