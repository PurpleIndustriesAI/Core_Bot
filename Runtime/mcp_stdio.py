"""Command Core stdio MCP adapter for the fixed loopback advisory mailbox.

The owner provisions CORE_BOT_LOCAL_BEARER in a private launcher. Never put it
in a manifest, command arguments or a bot prompt. No outbound URL is accepted.
"""
from __future__ import annotations
import argparse
import http.client
import json
import os
import sys
from transports import strict_json, credential

LIMIT=32768
REPLY_LIMIT=1048576
ALLOWED={'core_bot_advisory_send','core_bot_advisory_inbox'}
METHODS={'initialize','ping','tools/list','tools/call','notifications/initialized'}


def forward(port, token, message):
    if type(port) is not int or not 1024<=port<=65535:raise ValueError('invalid port')
    token=credential(token)
    if not isinstance(message,dict) or message.get('jsonrpc')!='2.0' or message.get('method') not in METHODS:raise ValueError('unsupported request')
    method=message['method'];params=message.get('params',{})
    if not isinstance(params,dict):raise ValueError('invalid parameters')
    if method=='tools/call' and (params.get('name') not in ALLOWED or 'id' not in message):raise ValueError('unsupported tool')
    if 'id' not in message and method!='notifications/initialized':raise ValueError('unsupported notification')
    raw=json.dumps(message,ensure_ascii=False,allow_nan=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('request too large')
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
    try:
        conn.request('POST','/mcp',body=raw,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','Accept':'application/json, text/event-stream'})
        response=conn.getresponse()
        if method=='notifications/initialized' and response.status==202:return None
        if response.status!=200 or response.getheader('Content-Type','').split(';')[0]!='application/json':raise ValueError('mailbox request refused or unconfirmed')
        body=response.read(REPLY_LIMIT+1)
        if len(body)>REPLY_LIMIT:raise ValueError('reply too large')
        reply=strict_json(body)
        if not isinstance(reply,dict) or reply.get('jsonrpc')!='2.0' or type(reply.get('id')) is not type(message.get('id')) or reply.get('id')!=message.get('id') or ('result' in reply)==('error' in reply):raise ValueError('reply identity not confirmed')
        return reply
    finally:conn.close()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=8784);args=p.parse_args()
    try:token=credential(os.environ['CORE_BOT_LOCAL_BEARER'])
    except (KeyError,ValueError):raise SystemExit('Private local bearer is required') from None
    while True:
        line=sys.stdin.buffer.readline(LIMIT+1)
        if not line:return
        if len(line)>LIMIT or not line.endswith(b'\n'):raise SystemExit('Invalid MCP frame')
        message=None
        try:
            message=strict_json(line);reply=forward(args.port,token,message)
        except Exception:
            if isinstance(message,dict) and 'id' not in message:continue
            rid=message.get('id') if isinstance(message,dict) else None
            if type(rid) not in (str,int):rid=None
            reply={'jsonrpc':'2.0','id':rid,'error':{'code':-32000,'message':'Mailbox request refused or unconfirmed. Do not replay automatically.'}}
        if reply is not None:print(json.dumps(reply,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
