import os
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))
endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"].strip()
model_name = os.environ["MODEL_DEPLOYMENT_NAME"].strip()
if not endpoint or not model_name:
        raise ValueError( "FOUNDRY_PROJECT_ENDPOINT and MODEL_DEPLOYMENT_NAME must be non-empty.")

with DefaultAzureCredential() as credential:
    with AIProjectClient(
        endpoint=endpoint,
        credential=credential,
    ) as project:
        # This client already targets the project's /openai/v1 route with Entra auth.
        with project.get_openai_client() as client:
            response = client.responses.create(
                model=model_name,
                input="What is the capital of France?",
            )
            print(f"answer: {response.output_text}")
