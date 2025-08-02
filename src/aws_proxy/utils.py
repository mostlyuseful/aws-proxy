import boto3
import requests
from botocore.exceptions import ClientError


def get_public_ip():
    """Fetches the public IP address of the user."""
    try:
        response = requests.get("https://checkip.amazonaws.com", timeout=5)
        response.raise_for_status()
        return response.text.strip()
    except requests.RequestException as e:
        raise ConnectionError(f"Could not retrieve public IP: {e}")  # noqa: B904


def get_available_regions():
    """Returns a list of available AWS EC2 regions."""
    session = boto3.session.Session()
    return session.get_available_regions("ec2")


def validate_region(region):
    """Validates that the provided region is a valid AWS EC2 region."""
    regions = get_available_regions()
    if region not in regions:
        raise ValueError(f"Invalid AWS region: {region}")


def validate_key_name(region, key_name):
    """Validates that the provided key name exists in AWS for the given region."""
    ec2 = boto3.client("ec2", region_name=region)
    try:
        response = ec2.describe_key_pairs(KeyNames=[key_name])
        if not response.get("KeyPairs"):
            raise ValueError(f"Key name '{key_name}' not found in region '{region}'.")
    except ClientError as e:
        raise ValueError(f"Error validating key name '{key_name}': {e}")  # noqa: B904
