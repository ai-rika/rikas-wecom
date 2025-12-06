# main.py
from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/")
async def root():
    return {"message": "Hello from FastAPI!"}


@app.post("/echo")
async def echo(request: Request):
    """
    用于测试 POST 是否转发正常。
    会把收到的 body 直接返回给调用者。
    """
    body = await request.body()
    return {
        "received": body.decode("utf-8")
    }


@app.get("/test")
async def test():
    return {"status": "Cloudflared tunnel works!"}
