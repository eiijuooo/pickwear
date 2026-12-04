"""UI-only state identity, no service score arithmetic."""
from uuid import uuid4

def install(state,body,payload):
    state['outfit']=body;state['outfit_input']=dict(payload)
    state['outfit_revision']=uuid4().hex;state['outfit_seen']={};state.pop('swap',None)

def seen_key(state,index,slot):return f"{state.get('outfit_revision')}:{index}:{slot}"

def add_seen(state,index,slot,rows):
    key=seen_key(state,index,slot)
    current=state.setdefault('outfit_seen',{}).get(key,[])
    state['outfit_seen'][key]=list(dict.fromkeys(current+[r['item_id'] for r in rows]))
