"""Project-local stdio MCP tool. Only enqueue text for the already bound Astra."""
import json
from pathlib import Path
import sys
from uuid import uuid4

import neon

TOOL = {
    "name": "send_to_astra",
    "description": "给本项目已配对的 Astra 发一封短消息。conversation_id 使用当前 Neon 的 SessionDuet 编号。只登记，不等待回复。",
    "inputSchema": {
        "type": "object",
        "properties": {
            "conversation_id": {"type": "string", "description":"当前 Neon 原生会话 UUID"},
            "text": {"type": "string", "minLength": 1, "maxLength": 2500},
            "message_id": {"type": "string", "description":"重试时沿用原信 UUID"}
        },
        "required": ["conversation_id", "text"],
        "additionalProperties": False
    }
}


def request(folder, method, params):
    if method == "initialize":
        supported = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
        version = params.get("protocolVersion")
        return {"protocolVersion": version if version in supported else supported[-1],
                "capabilities":{"tools":{}}, "serverInfo":{"name":"ccbridge", "version":"1.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools":[TOOL]}
    if method != "tools/call" or params.get("name") != TOOL["name"]:
        raise ValueError("未知操作")
    args = params.get("arguments")
    try:
        if not isinstance(args, dict) or set(args) - TOOL["inputSchema"]["properties"].keys():
            raise ValueError("只允许指定本端会话号、正文和可选的原信编号")
        cid = neon.uid(args["conversation_id"])
        if not isinstance(args.get("text"), str):
            raise ValueError("需要短正文")
        with neon.closing(neon.spool(folder)) as db:
            record = db.execute("SELECT model FROM seen WHERE neon=?", (cid,)).fetchone()
        if not record or "neon" not in record[0].lower():
            raise ValueError("项目尚未登记此 Neon 会话")
        receipt = neon.enqueue(folder, "neon", cid, args.get("message_id", uuid4()), args["text"])
        return {"content":[{"type":"text","text":json.dumps(receipt)}]}
    except (ValueError, KeyError, TypeError, OSError, neon.sqlite3.Error) as exc:
        return {"isError":True, "content":[{"type":"text","text":str(exc)[:240]}]}


def serve(folder):
    for line in sys.stdin:
        reply = {"jsonrpc":"2.0", "id":None}
        try:
            data = json.loads(line)
            if "id" not in data:
                continue
            reply["id"] = data["id"]
            reply["result"] = request(folder, data["method"], data.get("params", {}))
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            reply["error"] = {"code":-32602, "message":str(exc)[:200]}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    serve(Path(sys.argv[1]).resolve(strict=True))
