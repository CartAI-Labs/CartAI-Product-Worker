import logging

from google.cloud import translate_v3

from src.domain.ports import TranslationPort

logger = logging.getLogger(__name__)


class GCPTranslationAdapter(TranslationPort):
    """
    GCP implementation of the TranslationPort using google-cloud-translate.
    """

    def __init__(self, project_id: str) -> None:
        self.project_id = project_id
        # Initialize the async client
        self.client = translate_v3.TranslationServiceAsyncClient()

    async def translate_text(self, text: str, target_language: str) -> str:
        """
        Translates a given text into the target language.
        """
        if not text:
            return text

        try:
            logger.debug(f"Translating text to {target_language} via GCP Translate...")
            parent = f"projects/{self.project_id}/locations/global"

            response = await self.client.translate_text(
                request={
                    "parent": parent,
                    "contents": [text],
                    "mime_type": "text/plain",
                    "target_language_code": target_language,
                }
            )

            if response.translations:
                translated_text = response.translations[0].translated_text
                return translated_text

            logger.warning("No translation returned by GCP.")
            return text
        except Exception as e:
            logger.error(f"Error calling GCP Translation API: {e}")
            # Fallback to the original text so the pipeline doesn't break entirely
            return text
