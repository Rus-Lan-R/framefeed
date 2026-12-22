import asyncio
import os

from fastapi import FastAPI

app = FastAPI()


@app.get("/posts/{post_id}")
async def discussion(post_id: int):
    await asyncio.sleep(float(os.getenv("COMMENT_DELAY", "0")))
    return {
        1: ["The horizon almost disappears here."],
        2: ["That last bit of light on the ridge!"],
        3: ["I used to take this ferry home.", "Love the reflection."],
    }.get(post_id, [])
