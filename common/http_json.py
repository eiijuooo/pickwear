"""Measured JSON response construction; timings exclude client/network transport."""
from time import perf_counter
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

MILLISECONDS=1000


def json_response(content,status_code=200):
    start=perf_counter();encoded=jsonable_encoder(content)
    converted=(perf_counter()-start)*MILLISECONDS
    start=perf_counter();response=JSONResponse(encoded,status_code=status_code)
    rendered=(perf_counter()-start)*MILLISECONDS
    response.headers['Server-Timing']=f'json_prepare;dur={converted:.6f}, json_render;dur={rendered:.6f}'
    return response
