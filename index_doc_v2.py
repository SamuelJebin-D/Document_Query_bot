import os
from datetime import datetime, timedelta
from azure.storage.blob import BlobServiceClient
from azure.ai.formrecognizer import DocumentAnalysisClient
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex, SimpleField, SearchableField, SearchFieldDataType
)
from dotenv import load_dotenv

load_dotenv()
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_FORM_RECOGNIZER_ENDPOINT = os.getenv("AZURE_FORM_RECOGNIZER_ENDPOINT")
AZURE_FORM_RECOGNIZER_KEY = os.getenv("AZURE_FORM_RECOGNIZER_KEY")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_SEARCH_KEY")
AZURE_SEARCH_INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME")
OPENAI_DEPLOYMENT_NAME = os.getenv("OPENAI_DEPLOYMENT_NAME")
CONTAINER_NAME = os.getenv("CONTAINER_NAME")


blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
document_analysis_client = DocumentAnalysisClient(AZURE_FORM_RECOGNIZER_ENDPOINT, AzureKeyCredential(AZURE_FORM_RECOGNIZER_KEY))
search_index_client = SearchIndexClient(AZURE_SEARCH_ENDPOINT, AzureKeyCredential(AZURE_SEARCH_KEY))
search_client = SearchClient(AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_INDEX_NAME, AzureKeyCredential(AZURE_SEARCH_KEY))

def create_search_index():
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SearchableField(name="file_name", type=SearchFieldDataType.String, searchable=False, storable=True),  # File names are random, no need for search
        SearchableField(name="key_value_pairs", type=SearchFieldDataType.String, searchable=True, storable=True),  # Important for structured data
        SearchableField(name="text_content", type=SearchFieldDataType.String, searchable=True, storable=False)  # Important for free text search
    ]

    index = SearchIndex(name=AZURE_SEARCH_INDEX_NAME, fields=fields)
    search_index_client.create_or_update_index(index)
    print(f"Search index '{AZURE_SEARCH_INDEX_NAME}' is ready!")

def sanitize_document_key(blob_name):
    valid_key = blob_name.replace(".", "_").replace(" ", "_")  
    return valid_key

def analyze_document(blob_name, container_name):
    blob_client = blob_service_client.get_blob_client(container=container_name, blob=blob_name)
    blob_data = blob_client.download_blob().readall()

    poller = document_analysis_client.begin_analyze_document("prebuilt-document", document=blob_data)
    result = poller.result()

    key_value_pairs = {kv_pair.key.content: kv_pair.value.content for kv_pair in result.key_value_pairs if kv_pair.key and kv_pair.value}
    text_content = "\n".join([line.content for page in result.pages for line in page.lines])

    return key_value_pairs, text_content

def upload_document_to_search(blob_name, key_value_pairs, text_content):
    sanitized_key = sanitize_document_key(blob_name)

    document = {
        "id": sanitized_key,
        "file_name": blob_name,
        "key_value_pairs": str(key_value_pairs),
        "text_content": text_content
    }
    search_client.upload_documents(documents=[document])
    print(f" Uploaded document '{blob_name}' to Azure AI Search with ID '{sanitized_key}'!")

def process_and_store_documents(container_name):
    container_client = blob_service_client.get_container_client(container_name)
    blobs = container_client.list_blobs()

    for blob in blobs:
        print(f"Processing: {blob.name}")
        key_value_pairs, text_content = analyze_document(blob.name, container_name)
        upload_document_to_search(blob.name, key_value_pairs, text_content)

    print("All documents processed and stored in Azure AI Search!")

if __name__ == "__main__":
    print("Creating Azure AI Search Index...")
    create_search_index()

    print("Processing and storing documents...")
    process_and_store_documents(CONTAINER_NAME)
