import uuid
from fastapi import APIRouter, UploadFile, File, status
from src.domain.ports import EventPublisherPort, FileStoragePort

router = APIRouter(prefix="/api/v1/catalogs", tags=["Catalogs"])

_event_publisher: EventPublisherPort | None = None
_storage_port: FileStoragePort | None = None

def init_api(event_publisher: EventPublisherPort, storage_port: FileStoragePort) -> None:
    """Injects the required Ports into the API controller."""
    global _event_publisher, _storage_port
    _event_publisher = event_publisher
    _storage_port = storage_port

@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_catalog(
    file: UploadFile = File(...)
) -> dict[str, str]:
    """
    Receives the physical document, uploads it to S3, and publishes an event 
    to Kafka so the background worker can pick it up securely.
    """
    if _event_publisher is None or _storage_port is None:
        raise RuntimeError("API not initialized with required ports")

    # 1. Read file bytes (FastAPI limits RAM usage internally for large files)
    content = await file.read()
    unique_filename = f"{uuid.uuid4()}-{file.filename}"
    
    # 2. Upload to MinIO/S3 using our Port
    s3_uri = await _storage_port.upload_file(unique_filename, content)
    
    # 3. Publish to Kafka (catalog.raw) ensuring resilience!
    await _event_publisher.publish_raw_catalog_received(s3_uri)
    
    # 4. Return immediately. No background tasks in memory.
    return {
        "status": "upload_accepted",
        "message": "The catalog has been saved and queued for processing via Kafka.",
        "tracking_uri": s3_uri
    }
