"""Private loopback transport. The Java application is the only persistence authority."""
import asyncio
import os
import secrets

import uvicorn
from fastapi import FastAPI, Header, HTTPException
from v3 import Team
from v4 import Discussion
from model import generation

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
serial=asyncio.Lock()


@app.get("/health")
def health():
    return {"version":4}


def authorize(header):
    token = os.getenv("WORKSPACE_AGENT_TOKEN", "")
    if not token or not secrets.compare_digest(header.encode(),token.encode()):
        raise HTTPException(401,"unauthorized")


# In-flight public messages only. Persistent history is written by Spring at commit.
active = {}


@app.get("/v4/progress/{ticket}")
async def progress(ticket:str, x_workspace_token:str=Header(default="")):
    authorize(x_workspace_token)
    return active.get(ticket, {}).get("messages", [])


@app.post("/v4/stop/{ticket}")
async def stop(ticket:str, x_workspace_token:str=Header(default="")):
    authorize(x_workspace_token)
    if ticket in active:
        active[ticket]["stop"] = True
    return {}


@app.post("/v4/turn")
async def discuss(payload:dict, x_workspace_token:str=Header(default="")):
    authorize(x_workspace_token)
    ticket = payload["ticket"]
    state = active[ticket] = {"messages": [], "stop": False}
    def publish(log):
        if state["stop"]:
            raise ValueError("已停止")
        state["messages"] = [{k:c[k] for k in ("role","message","respond_to","id","withdrawn") if k in c}
                             for c in log if "message" in c]
    try:
        async with serial:
            if state["stop"]:
                raise HTTPException(409,"已停止")
            token = generation.set(payload.pop("generation", None))
            try:
                return await Discussion(payload,publish=publish).run()
            finally:
                generation.reset(token)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(409 if state["stop"] else 502,"讨论未交付") from exc
    finally:
        active.pop(ticket,None)


@app.post("/v3/turn")
async def turn(payload:dict, x_workspace_token:str=Header(default="")):
    authorize(x_workspace_token)
    async with serial:
        try:
            return await Team(payload).run()
        except (ValueError,KeyError,TypeError,StopIteration) as exc:
            raise HTTPException(422,"无法交付，请检查材料、角色或模型输出") from exc
        except Exception as exc:
            raise HTTPException(502,"智能体执行失败") from exc


def serve():
    if not os.getenv("WORKSPACE_AGENT_TOKEN"):
        raise SystemExit("请设置 WORKSPACE_AGENT_TOKEN")
    uvicorn.run(app,host="127.0.0.1",port=int(os.getenv("WORKSPACE_AGENT_PORT","8765")),access_log=False)
