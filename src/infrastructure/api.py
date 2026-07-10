import uuid
from fastapi import APIRouter, UploadFile, File, BackgroundTasks, status
from src.application.process_catalog import ProcessCatalogUseCase

# In Java (Spring), this is equivalent to a @RestController
router = APIRouter(prefix="/api/v1/catalogs", tags=["Catalogs"])

# Since we don't use magic DI containers, we hold a reference to the Use Case
_use_case: ProcessCatalogUseCase | None = None

def init_api(use_case: ProcessCatalogUseCase) -> None:
    """Injects the required Use Case into the API controller."""
    global _use_case
    _use_case = use_case

@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_catalog(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
) -> dict[str, str]:
    """
    Receives the physical document, enqueues the processing task in the background,
    and returns a 202 Accepted immediately.
    """
    if _use_case is None:
        raise RuntimeError("API not initialized with ProcessCatalogUseCase")

    # 1. Read the uploaded file. 
    # In a real scenario, we would save this to S3/Disk and pass the URL to the UseCase.
    content = await file.read()
    text_content = content.decode("utf-8", errors="ignore") 
    source_identifier = f"catalog-{uuid.uuid4()}-{file.filename}"
    
    # 2. Enqueue the heavy task (FastAPI native Background Tasks).
    # In Java, this would be akin to using @Async or an ExecutorService.
    background_tasks.add_task(_use_case.execute, text_content, source_identifier)
    
    # 3. Return immediately to prevent timeouts in Cartai-WEB
    return {
        "status": "processing_started",
        "message": "The catalog is being processed in the background.",
        "tracking_id": source_identifier
    }
