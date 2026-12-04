"""Server-side gateway client. Credentials only read from the role's .env file."""
import os
from pathlib import Path
from time import perf_counter
import httpx
from dotenv import dotenv_values

TIMEOUT=10


class OperatorClient:
    def __init__(self,base=None,client=None):
        self.base=base or os.environ.get('API_GATEWAY_URL','http://localhost:8000')
        self.client=client or httpx.Client(timeout=TIMEOUT,trust_env=False)
        self.token=dotenv_values(Path(os.environ.get('SETTINGS_FILE','/run/settings/.env')),interpolate=False).get('ADMIN_TOKEN')
    def call(self,path,payload=None,method='GET'):
        headers={'X-Admin-Token':self.token} if path.startswith('/api/admin/') and self.token else {}
        start=perf_counter()
        try:
            response=self.client.request(method,self.base+path,headers=headers,
                **({'params':payload} if method=='GET' else {'json':payload}))
            body=response.json()
            return {'status':response.status_code,'body':body,'http_ms':(perf_counter()-start)*1000}
        except (httpx.HTTPError,ValueError):
            return {'status':503,'body':{'error':'gateway_unavailable','value':None,'degraded':['gateway']},
                    'http_ms':(perf_counter()-start)*1000}
    def image(self,item_id):
        from urllib.parse import quote
        try:
            response=self.client.get(self.base+'/api/images/'+quote(str(item_id),safe='')+'?size=thumb')
            if response.status_code==200 and response.headers.get('content-type','').startswith('image/'):
                return response.content
        except httpx.HTTPError:pass
        return None
    def close(self):self.client.close()
