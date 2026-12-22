import asyncio
import os

from fastapi import FastAPI

from gallery import POSTS

app = FastAPI()
COMMENTS = {post_id: [comment] for post_id, *_, comment in POSTS if comment}
COMMENTS[100].append("Was this taken from a drone?")
COMMENTS[98].append("The sound of the sea takes me right back.")
COMMENTS[99].append("That pink only lasts a minute.")


@app.get("/posts/{post_id}")
async def discussion(post_id: int):
    await asyncio.sleep(float(os.getenv("COMMENT_DELAY", "0")))
    return COMMENTS.get(post_id, [])
