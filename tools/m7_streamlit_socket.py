"""Actual Streamlit WebSocket execution; deliberately not a browser test."""
import asyncio,json,time
from tornado.websocket import websocket_connect
from tornado.httpclient import HTTPRequest
from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
TIMEOUT=60
async def main():
    ws=await websocket_connect(HTTPRequest('ws://127.0.0.1:8501/_stcore/stream',headers={'Origin':'http://127.0.0.1:8501'}),subprotocols=['streamlit'])
    msg=BackMsg();msg.rerun_script.query_string='';ws.write_message(msg.SerializeToString(),binary=True)
    result={'transport':'real WebSocket, not browser','connected':True,'exceptions':[],'tabs':[],'finished':False}
    until=time.monotonic()+TIMEOUT
    while time.monotonic()<until:
        raw=await asyncio.wait_for(ws.read_message(),timeout=TIMEOUT)
        if raw is None:break
        msg=ForwardMsg();msg.ParseFromString(raw)
        if msg.HasField('delta'):
            d=msg.delta
            if d.HasField('new_element') and d.new_element.HasField('exception'):
                result['exceptions'].append({'type':d.new_element.exception.type,'message':d.new_element.exception.message})
            if d.HasField('add_block') and d.add_block.HasField('tab'):result['tabs'].append(d.add_block.tab.label)
        if msg.HasField('script_finished'):
            result['finished']=True;break
    ws.close();print(json.dumps(result,ensure_ascii=False))
    assert result['finished'] and not result['exceptions'] and len(result['tabs'])==9
if __name__=='__main__':asyncio.run(main())
