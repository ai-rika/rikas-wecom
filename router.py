from fastapi import APIRouter
from callback import wecom_verify, wecom_callback

router = APIRouter()

router.add_api_route(
    "/wecom/callback",
    endpoint=wecom_verify,
    methods=["GET"]
)

router.add_api_route(
    "/wecom/callback",
    endpoint=wecom_callback,
    methods=["POST"]
)
