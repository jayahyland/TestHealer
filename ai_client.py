import boto3
from anthropic import AnthropicBedrock
import config

# Use the AWS SSO profile to get credentials via the standard credential chain
_session = boto3.Session(profile_name=config.AWS_PROFILE, region_name=config.AWS_REGION)
_credentials = _session.get_credentials().get_frozen_credentials()

_client = AnthropicBedrock(
    aws_access_key=_credentials.access_key,
    aws_secret_key=_credentials.secret_key,
    aws_session_token=_credentials.token,
    aws_region=config.AWS_REGION,
)


def ask(system, user_message, max_tokens=4096):
    """Text-in, text-out Claude call."""
    response = _client.messages.create(
        model=config.BEDROCK_MODEL_ID,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user_message}],
    )
    return response.content[0].text


def ask_with_image(system, text, image_b64, media_type="image/png", max_tokens=4096):
    """Text + image call for self-healing with screenshots."""
    response = _client.messages.create(
        model=config.BEDROCK_MODEL_ID,
        max_tokens=max_tokens,
        system=system,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": media_type,
                        "data": image_b64,
                    },
                },
                {"type": "text", "text": text},
            ],
        }],
    )
    return response.content[0].text
