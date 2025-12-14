from typing import Any, Dict, Optional, Union, TypedDict, Literal

class MultimodalContent(TypedDict, total=False):
    type: str                     # "image" | "audio" | "video" | "file" | ...
    url: str
    caption: str
    original_media_id: str
    mime_type: str
    file_size: int
    file_sha256: str

class ProcessedMessagePayload(TypedDict, total=False):
    platform: str
    channel: str
    date_time: str

    original_type: str            # MIME，比如 "image/jpeg"
    content_type: str             # "text" | "image" | "audio" | "video" | "file" | "link" | "location" | "miniprogram" | "msgmenu" | ...
    content: Union[str, MultimodalContent, Dict[str, Any]]
