"""Explicit owner requests to a single authenticated local Basalt session."""
import asyncio
import json
import threading
from aiohttp import web
from .basalt_connection import connect, load_session, MODEL, SYSTEM
from . import basalt_remote as remote
from .local_trial import TrialError, LocalHTTPError, MAX_CONTEXT
from .transports import strict_json

_lock=threading.Lock()
MAX_BODY=120000


def response(body,status=200):
    return web.json_response(body,status=status,headers={'Cache-Control':'no-store'})


def work(body=None):
    if not _lock.acquire(blocking=False):
        return {'status':'busy','detail':'One local request is already active.'},409
    try:
        if body is None:
            _,cid=remote.session() if remote.enabled() else connect()
            return {'status':'connected','model':MODEL,'connection_id':cid,'inference_verified':False},200
        model,cid=remote.session() if remote.enabled() else load_session()
        if cid!=body['connection_id']:
            return {'status':'session_changed','detail':'Reconnect to the current Basalt session.'},409
        content=model.chat(MODEL,[{'role':'system','content':SYSTEM}]+body['messages'],max_tokens=2048)
        return {'status':'complete','model':MODEL,'content':content,'connection_id':cid},200
    except LocalHTTPError as e:
        return {'status':'unavailable','detail':f'Basalt HTTP {e.status}. Check the current server and authorized session. No retry.'},409
    except TrialError as e:
        # Only the adapter's own fixed diagnostic strings reach the UI.
        return {'status':'unavailable','detail':str(e)},409
    except Exception:
        return {'status':'unavailable','detail':'Local session verification failed. Check the gateway user and active Basalt session.'},409
    finally:_lock.release()


def validate(body):
    import re
    if not isinstance(body,dict) or set(body)!={'connection_id','messages'} or not isinstance(body['connection_id'],str) or not re.fullmatch(r'[a-f0-9]{64}',body['connection_id']):
        raise ValueError('Invalid request')
    rows=body['messages']
    if not isinstance(rows,list) or not 1<=len(rows)<=31 or len(rows)%2!=1:
        raise ValueError('Invalid history')
    for i,row in enumerate(rows):
        if not isinstance(row,dict) or set(row)!={'role','content'} or row['role']!=('user' if i%2==0 else 'assistant') or not isinstance(row['content'],str) or not row['content'].strip():
            raise ValueError('Invalid history')
    if sum(len(r['content']) for r in rows)+len(SYSTEM)>MAX_CONTEXT:
        raise ValueError('Context limit')
    return body


async def basalt_connect(request,ctx):
    gate=getattr(ctx,'require_owner',None)
    if not callable(gate):return response({'error':'Owner authorization required'},403)
    denied=await gate(request,'basalt_connect')
    if denied is not None:return denied
    body,status=await asyncio.to_thread(work)
    return response(body,status)


async def basalt_chat(request,ctx):
    gate=getattr(ctx,'require_owner',None)
    if not callable(gate):return response({'error':'Owner authorization required'},403)
    denied=await gate(request,'basalt_chat')
    if denied is not None:return denied
    if request.content_type!='application/json':return response({'error':'Expected JSON'},415)
    try:
        if request.content_length is not None and request.content_length>MAX_BODY:raise ValueError('Request too large')
        raw=bytearray()
        async for chunk in request.content.iter_chunked(16384):
            raw.extend(chunk)
            if len(raw)>MAX_BODY:raise ValueError('Request too large')
        data=validate(strict_json(raw))
    except (ValueError,TypeError,RecursionError):return response({'error':'Invalid or oversized local chat request'},400)
    body,status=await asyncio.to_thread(work,data)
    return response(body,status)
