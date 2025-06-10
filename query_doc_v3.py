import os
from datetime import datetime, timedelta
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from openai import AzureOpenAI  
from fuzzywuzzy import fuzz
import azure.cognitiveservices.speech as speechsdk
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
search_client = SearchClient(AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_INDEX_NAME, AzureKeyCredential(AZURE_SEARCH_KEY))
openai_client = AzureOpenAI(api_key=AZURE_OPENAI_API_KEY, azure_endpoint=AZURE_OPENAI_ENDPOINT, api_version="2023-05-15")

def search_documents_for_query(user_query):
    search_results_len = list(search_client.search(search_text=user_query, top=350))
    search_results = search_client.search(search_text=user_query, top=len(search_results_len))  # Get top 5 matches
    print(len(search_results_len))
    matching_files = []

    count = 1
    for result in search_results:
        file_name = result["file_name"]
        key_value_pairs = result["key_value_pairs"]
        text_content = result["text_content"]


        prompt = f"""
        The user asked: "{user_query}".
        Thed35e document '{file_name}' contains:
        - Key-Value Pairs: {key_value_pairs}
        - Text Content: {text_content[:500]}  # Limited to 500 characters for brevity

        Your task is to determine if this document is relevant to the user's query. Consider the following:
        1. Does the document contain information that matches the user's query, accounting for variations in spelling, pronunciation, or formatting (e.g., "Antony" vs. "Anthony", "nandakumar" vs. "Nanda Kumar")?
        2. Does the document provide useful information related to the user's query, even if it is not an exact match?
        3. Ignore minor differences such as spaces, hyphens, or capitalization.

        If the document is relevant based on the above criteria, answer with 'Yes'. Otherwise, answer with 'No'.
        """
        try:
            response = openai_client.chat.completions.create(
            model=OPENAI_DEPLOYMENT_NAME,
            messages=[{"role": "system", "content": "You are a helpful assistant that determines document relevance."},
                      {"role": "user", "content": prompt}],
            max_tokens=1000
            )
        except Exception as e:
            print(f"Error : {e}")
            continue
        # print(response)
        # print(response.choices[0].message.content)
        ai_result = response.choices[0].message.content.strip().lower()

        # print(f"AI result for '{file_name}': {ai_result}")

        if ai_result == "yes":
            matching_files.append(file_name)
            print("Found")
        else:
            
            print(file_name," ",count)
            count = count+1

        # file_name_similartiy = fuzz.partial_ratio(user_query.lower(), file_name.lower())
        # text_content_similarity = fuzz.partial_ratio(user_query.lower(),text_content.lower())
        # if file_name_similartiy > 80 or text_content_similarity > 80:
        #     matching_files.append(file_name)
    return matching_files

def generate_download_link(blob_name):
    blob_client = blob_service_client.get_blob_client(CONTAINER_NAME, blob_name)

    sas_token = generate_blob_sas(
        account_name=blob_service_client.account_name,
        container_name=CONTAINER_NAME,
        blob_name=blob_name,
        account_key=blob_service_client.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(hours=1)  
    )

    return blob_client.url + "?" + sas_token

def chatbot_query(user_query):
    matching_files = search_documents_for_query(user_query)

    if not matching_files:
        return "No relevant documents found."

    response = "**Matching Documents:**\n"
    for file in matching_files:
        download_link = generate_download_link(file)
        response += f"- [{file}]({download_link})\n"

    return response


SPEECH_KEY = "2v27IvIFYCqJzY3wzY2KjGz7kSqcnnRfmxoihYQk1MnhmEw51KLQJQQJ99ALACYeBjFXJ3w3AAAYACOGaFXH"
SPEECH_REGION = "eastus"

def recognize_from_microphone():
    speech_config = speechsdk.SpeechConfig(subscription=SPEECH_KEY, region=SPEECH_REGION)
    speech_config.speech_recognition_language="en-US"

    audio_config = speechsdk.audio.AudioConfig(use_default_microphone=True)
    speech_recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)

    print("Speak into your microphone.")
    speech_recognition_result = speech_recognizer.recognize_once_async().get()

    if speech_recognition_result.reason == speechsdk.ResultReason.RecognizedSpeech:
        print("Recognized: {}".format(speech_recognition_result.text))
        return speech_recognition_result.text
    elif speech_recognition_result.reason == speechsdk.ResultReason.NoMatch:
        print("No speech could be recognized: {}".format(speech_recognition_result.no_match_details))
    elif speech_recognition_result.reason == speechsdk.ResultReason.Canceled:
        cancellation_details = speech_recognition_result.cancellation_details
        print("Speech Recognition canceled: {}".format(cancellation_details.reason))
        if cancellation_details.reason == speechsdk.CancellationReason.Error:
            print("Error details: {}".format(cancellation_details.error_details))
    return None


if __name__ == "__main__":
    user_query = input("🔍 Enter your search query: ")
    response = chatbot_query(user_query)
    print(response)
