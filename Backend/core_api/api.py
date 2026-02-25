from ninja import NinjaAPI, Schema
from .auth import JWTAuth
from django.conf import settings
from openai import OpenAI

api = NinjaAPI(auth=JWTAuth())

client = OpenAI(api_key=settings.OPENAI_API_KEY)


class ChatIn(Schema):
    message: str


class ChatOut(Schema):
    response: str


@api.get("/protected")
def protected(request):
    return {
        "message": "You are authenticated",
        "email": request.user.email
    }


@api.post("/chat", response=ChatOut)
def chat(request, payload: ChatIn):
    user = request.user

    completion = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are MetaGo AI."},
            {"role": "user", "content": payload.message},
        ],
    )

    reply = completion.choices[0].message.content

    return {"response": reply}