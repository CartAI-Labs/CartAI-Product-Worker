import logging

from aioboto3 import Session

from src.domain.ports import FileStoragePort

logger = logging.getLogger(__name__)


class MinioStorageAdapter(FileStoragePort):
    """
    MinIO (S3-compatible) implementation of the FileStoragePort.
    Uses aioboto3 for fully asynchronous I/O operations.
    """

    def __init__(self, endpoint_url: str, access_key: str, secret_key: str, bucket_name: str) -> None:
        self.endpoint_url = endpoint_url
        self.access_key = access_key
        self.secret_key = secret_key
        self.bucket_name = bucket_name
        self._session = Session()

    async def upload_file(self, file_name: str, content: bytes) -> str:
        """
        Uploads bytes to MinIO and returns the custom s3:// URI.
        """
        async with self._session.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
        ) as s3_client:
            await s3_client.put_object(Bucket=self.bucket_name, Key=file_name, Body=content)
            uri = f"s3://{self.bucket_name}/{file_name}"
            logger.info(f"File uploaded to MinIO: {uri}")
            return uri

    async def download_file(self, file_uri: str) -> bytes:
        """
        Downloads the file from MinIO given its custom s3:// URI.
        """
        if not file_uri.startswith(f"s3://{self.bucket_name}/"):
            raise ValueError(f"Invalid URI format or bucket mismatch: {file_uri}")

        file_key = file_uri.replace(f"s3://{self.bucket_name}/", "")

        async with self._session.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
        ) as s3_client:
            response = await s3_client.get_object(Bucket=self.bucket_name, Key=file_key)
            # We must await the read of the async stream in aioboto3
            async with response["Body"] as stream:
                content = await stream.read()
            logger.debug(f"File downloaded from MinIO: {file_uri}")
            return content

    async def setup_bucket(self) -> None:
        """
        Ensures the bucket exists, creating it if it does not.
        Also enforces a 7-day expiration lifecycle policy on the bucket.
        """
        try:
            async with self._session.client(
                "s3",
                endpoint_url=self.endpoint_url,
                aws_access_key_id=self.access_key,
                aws_secret_access_key=self.secret_key,
            ) as s3_client:
                response = await s3_client.list_buckets()
                buckets = [b["Name"] for b in response.get("Buckets", [])]
                if self.bucket_name not in buckets:
                    logger.info(f"Bucket '{self.bucket_name}' not found. Creating it...")
                    await s3_client.create_bucket(Bucket=self.bucket_name)
                    logger.info(f"Bucket '{self.bucket_name}' created successfully.")
                else:
                    logger.info(f"Bucket '{self.bucket_name}' already exists.")

                # Apply 7-day retention lifecycle policy
                lifecycle_config = {
                    "Rules": [
                        {
                            "ID": "Expire Old Catalogs Weekly",
                            "Filter": {"Prefix": ""},
                            "Status": "Enabled",
                            "Expiration": {"Days": 7},
                        }
                    ]
                }
                await s3_client.put_bucket_lifecycle_configuration(
                    Bucket=self.bucket_name, LifecycleConfiguration=lifecycle_config
                )
                logger.info(f"Enforced 7-day retention policy on '{self.bucket_name}'.")
        except Exception as e:
            logger.error(f"Failed to setup MinIO bucket: {e}")
            raise
