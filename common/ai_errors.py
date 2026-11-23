"""Allowlisted, redacted provider diagnostics; never store requests or headers."""
import json,re
MAX_ERROR_TEXT=1200

def provider_error(error,secrets=()):
    def clean(value):
        text=str(value or '')
        for secret in secrets:
            if secret:text=text.replace(str(secret),'[REDACTED]')
        text=re.sub(r'AIza[\w-]+|Bearer\s+\S+|(?i:api[_-]?key)[=:]\s*\S+','[REDACTED]',text)
        return text[:MAX_ERROR_TEXT]
    data=getattr(error,'details',None)
    if isinstance(data,str):
        try:data=json.loads(data)
        except ValueError:data={'message':data}
    response=getattr(error,'response',None)
    if not isinstance(data,(dict,list)) and response is not None:
        try:data=response.json()
        except Exception:data=None
    root=data.get('error',data) if isinstance(data,dict) else data
    if isinstance(root,str):root={'message':root}
    messages=[];fields=[];reasons=[]
    def walk(node):
        if isinstance(node,dict):
            for key,value in node.items():
                if key in ('message','msg','description') and isinstance(value,str):messages.append(clean(value))
                elif key in ('field','path','loc'):fields.append(clean(value))
                elif key == 'reason' and isinstance(value,str):reasons.append(clean(value))
                elif key in ('details','fieldViolations','violations','detail','errors'):walk(value)
        elif isinstance(node,list):
            for value in node:walk(value)
    walk(root)
    message=clean(getattr(error,'message',None)) or '; '.join(dict.fromkeys(messages))
    return {'code':getattr(error,'code',None),'status':clean(getattr(error,'status',None)) or (clean(root.get('status')) if isinstance(root,dict) else ''),
        'message':message or 'provider error message unavailable','fields':list(dict.fromkeys(fields)),
        'reasons':list(dict.fromkeys(reasons)),
        'response_shape':list(data) if isinstance(data,dict) else type(data).__name__}
