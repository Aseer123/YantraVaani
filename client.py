import os
import ssl

from google import genai
from google.genai import types

INSECURE_SSL = os.getenv("DEV_INSECURE_SSL", "1") != "0"
GEMINI_API_VERSION = "v1beta"
DEFAULT_VERTEX_LOCATION = "asia-south1"


def http_options(api_version):
    if not INSECURE_SSL:
        return types.HttpOptions(api_version=api_version)
    return types.HttpOptions(
        api_version=api_version,
        client_args={"verify": False},
        async_client_args={"ssl": ssl._create_unverified_context()},
    )


def make_client():
    project = os.getenv("GOOGLE_CLOUD_PROJECT")
    if project:
        location = os.getenv("GOOGLE_CLOUD_LOCATION", DEFAULT_VERTEX_LOCATION)
        return genai.Client(vertexai=True, project=project, location=location, http_options=http_options(None))
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        return None
    return genai.Client(api_key=key, http_options=http_options(GEMINI_API_VERSION))


if INSECURE_SSL:
    print("WARNING: TLS certificate verification is DISABLED (DEV_INSECURE_SSL). Dev use only.")
