
import os
import hmac
import requests
from pydantic import BaseModel
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import StreamingResponse

load_dotenv()

app = FastAPI(
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)

LOCAL_STREAM_TOKEN = os.getenv("LOCAL_STREAM_TOKEN", "").strip()
LOCAL_STREAM_URL = os.getenv(
    "LOCAL_INTERNAL_STREAM_URL",
    "http://127.0.0.1:8000/internal/video_feed"
).strip()
LOCAL_CONTROL_URL = os.getenv(
    "LOCAL_CONTROL_URL",
    "http://127.0.0.1:8000/internal/switch-source"
).strip()


class SourceRequest(BaseModel):
    source: str

@app.get("/video_feed")
def video_feed(request: Request):

    if not LOCAL_STREAM_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Stream token is not configured."
        )

    authorization = request.headers.get("authorization", "")

    if not hmac.compare_digest(
        authorization,
        f"Bearer {LOCAL_STREAM_TOKEN}"
    ):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized."
        )

    try:
        upstream = requests.get(
            LOCAL_STREAM_URL,
            headers={
                "Authorization": f"Bearer {LOCAL_STREAM_TOKEN}"
            },
            stream=True,
            timeout=(10, None)
        )

        if upstream.status_code != 200:
            status_code = upstream.status_code
            upstream.close()

            raise HTTPException(
                status_code=status_code,
                detail="Local TrafficSense stream unavailable."
            )

    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Cannot connect to local TrafficSense."
        )

    def stream_video():
        try:
            for chunk in upstream.iter_content(chunk_size=8192):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    return StreamingResponse(
        stream_video(),
        media_type=upstream.headers.get(
            "Content-Type",
            "multipart/x-mixed-replace; boundary=frame"
        ),
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff"
        }
    )
@app.post("/switch-source")
def switch_source(payload: SourceRequest, request: Request):

    if not LOCAL_STREAM_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Stream token is not configured."
        )

    authorization = request.headers.get("authorization", "")

    if not hmac.compare_digest(
        authorization,
        f"Bearer {LOCAL_STREAM_TOKEN}"
    ):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized."
        )

    source = payload.source.strip().lower()

    if source not in ("video", "cctv"):
        raise HTTPException(
            status_code=400,
            detail="Source must be 'video' or 'cctv'."
        )

    try:
        upstream = requests.post(
            LOCAL_CONTROL_URL,
            json={"source": source},
            headers={
                "Authorization": f"Bearer {LOCAL_STREAM_TOKEN}"
            },
            timeout=(5, 15)
        )

        if upstream.status_code != 200:
            try:
                error_data = upstream.json()
            except ValueError:
                error_data = upstream.text[:500]

            print(
                f"[SOURCE CONTROL ERROR] "
                f"Status: {upstream.status_code}, "
                f"Response: {error_data}"
            )

            raise HTTPException(
                status_code=upstream.status_code,
                detail=str(error_data)
            )

        return upstream.json()

    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Cannot connect to local TrafficSense."
        )