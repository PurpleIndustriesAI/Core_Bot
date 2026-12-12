"""Owner-only read of a local derived catalog. No memory mutations, no host imports."""
from dataclasses import dataclass
from pathlib import Path
import asyncio
import re
import sqlite3
from aiohttp import web
from .memory_catalog import MemoryCatalog, Refused
from .vault_sync import read_status
from .basalt_routes import basalt_connect, basalt_chat

@dataclass(frozen=True)
class Route:
    method: str
    path: str
    handler: object

SLOT = re.compile(r'corebot_[a-f0-9]{32}\Z')

def response(body,status=200):
    return web.json_response(body,status=status,headers={'Cache-Control':'no-store'})

def _read(data_dir,slot):
    root=Path(data_dir).resolve();directory=root/'catalogs';path=directory/(slot+'.sqlite3')
    # The app data directory and catalog writer are owner controlled. Do not
    # follow symlinks or junctions into another location. No caller path.
    if directory.is_symlink() or path.is_symlink() or directory.resolve()!=directory or path.resolve()!=path:
        return {'status':'unavailable'},409
    if not path.is_file():return {'status':'not_connected'},200
    try:
        catalog=MemoryCatalog(path,scope=slot,read_only=True)
        audit=catalog.audit();inventory=catalog.inventory()
    except (Refused,sqlite3.Error,OSError,ValueError):
        return {'status':'unavailable'},409
    return {'status':'not_connected' if not audit['source_count'] else 'healthy' if audit['healthy'] else 'needs_review','audit':audit,'categories':inventory,'source':'local_projection','live_sync_verified':False},200

async def memory_status(request,ctx):
    gate=getattr(ctx,'require_owner',None)
    if not callable(gate):return response({'error':'owner authorization required'},403)
    denied=await gate(request,'memory_status')
    if denied is not None:return denied
    slot=request.match_info.get('slot','')
    if not isinstance(slot,str) or not SLOT.fullmatch(slot):return response({'error':'invalid bot identity'},400)
    directory=getattr(ctx,'data_dir',None)
    if directory is None:return response({'status':'unavailable'},503)
    body,status=await asyncio.to_thread(_read,directory,slot)
    return response(body,status)

async def rules_status(request,ctx):
    gate=getattr(ctx,'require_owner',None)
    if not callable(gate):return response({'error':'owner authorization required'},403)
    denied=await gate(request,'rules_status')
    if denied is not None:return denied
    directory=getattr(ctx,'data_dir',None)
    if directory is None:return response({'status':'unavailable'},503)
    try:body=await asyncio.to_thread(read_status,directory)
    except (OSError,ValueError,TypeError,RecursionError):return response({'status':'unavailable'},409)
    return response(body)

def register_routes(ctx):return [Route('GET','/memory/status/{slot}',memory_status),Route('GET','/rules/status',rules_status),Route('POST','/basalt/connect',basalt_connect),Route('POST','/basalt/chat',basalt_chat)]
