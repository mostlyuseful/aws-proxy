import json
import os
import subprocess
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError
from platformdirs import user_state_dir
from rich.console import Console
from rich.table import Table

STATE_PATH = Path(user_state_dir("aws-proxy")) / "state.json"


class ProxyInstance:
    def __init__(self, id, region, public_ip):  # noqa: A002
        self.id = id
        self.region = region
        self.public_ip = public_ip


def create_proxy_instance(region, key_name, public_ip):
    client = boto3.client("ec2", region_name=region)
    iam = boto3.client("iam")

    # 1. Get latest Amazon Linux 2 AMI
    images = client.describe_images(
        Owners=["amazon"],
        Filters=[
            {"Name": "name", "Values": ["amzn2-ami-hvm-*-x86_64-gp2"]},
            {"Name": "state", "Values": ["available"]},
        ],
    )
    images_sorted = sorted(
        images["Images"], key=lambda x: x["CreationDate"], reverse=True
    )
    image_id = images_sorted[0]["ImageId"]

    # 2. Security Group
    sg_name = "aws-proxy-sg"
    sgs = client.describe_security_groups(
        Filters=[{"Name": "group-name", "Values": [sg_name]}]
    )
    if sgs["SecurityGroups"]:
        sg_id = sgs["SecurityGroups"][0]["GroupId"]
    else:
        sg = client.create_security_group(
            GroupName=sg_name,
            Description="Security group for aws-proxy",
        )
        sg_id = sg["GroupId"]
        client.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[
                {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [{"CidrIp": f"{public_ip}/32"}],
                }
            ],
        )

    # 3. IAM Role & Instance Profile (check and create if missing)
    instance_profile = "aws-proxy-instance-profile"
    role_name = "aws-proxy-role"
    profile_exists = False
    try:
        iam.get_instance_profile(InstanceProfileName=instance_profile)
        profile_exists = True
    except iam.exceptions.NoSuchEntityException:
        profile_exists = False

    if not profile_exists:
        print(
            f"[DEBUG] Instance profile '{instance_profile}' not found. Creating IAM role and profile..."
        )
        # Create role if missing
        try:
            iam.get_role(RoleName=role_name)
        except iam.exceptions.NoSuchEntityException:
            assume_role_policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {"Service": "ec2.amazonaws.com"},
                        "Action": "sts:AssumeRole",
                    }
                ],
            }
            iam.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=json.dumps(assume_role_policy),
                Description="Role for aws-proxy EC2 instance",
            )
            # Attach AmazonEC2ReadOnlyAccess as a minimal example
            # Create and attach a custom policy for self-termination
            termination_policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": "ec2:TerminateInstances",
                        "Resource": "*",
                    }
                ],
            }
            try:
                policy_resp = iam.create_policy(
                    PolicyName="aws-proxy-self-terminate",
                    PolicyDocument=json.dumps(termination_policy),
                    Description="Allow EC2 instance to terminate itself",
                )
                policy_arn = policy_resp["Policy"]["Arn"]
            except iam.exceptions.EntityAlreadyExistsException:
                policy_arn = f"arn:aws:iam::{iam.get_user()['User']['Arn'].split(':')[4]}:policy/aws-proxy-self-terminate"
            iam.attach_role_policy(RoleName=role_name, PolicyArn=policy_arn)
        # Create instance profile
        iam.create_instance_profile(InstanceProfileName=instance_profile)
        # Add role to profile
        iam.add_role_to_instance_profile(
            InstanceProfileName=instance_profile, RoleName=role_name
        )
        # Wait for propagation
        time.sleep(10)
        print(
            f"[DEBUG] Created instance profile '{instance_profile}' and role '{role_name}'."
        )

    # 4. UserData script with self-termination logic
    user_data = """#!/bin/bash
# sudo yum update -y
# Check for SSH connections every 5 minutes
# If no connections for 60 minutes, terminate instance
INACTIVITY_MINUTES=60
CHECK_INTERVAL=300  # 5 minutes
MAX_CHECKS=$((INACTIVITY_MINUTES * 60 / CHECK_INTERVAL))
inactive_count=0
INSTANCE_ID=$(curl -s http://169.254.169.254/latest/meta-data/instance-id)
REGION=$(curl -s http://169.254.169.254/latest/meta-data/placement/region)
echo "Will check every $CHECK_INTERVAL seconds for inactivity until $INACTIVITY_MINUTES minutes have passed."
while [ $inactive_count -lt $MAX_CHECKS ]; do
    # Check if there are any SSH connections
    active_connections=$(who | grep -c pts)
    echo "Active SSH connections: $active_connections"
    if [ $active_connections -gt 0 ]; then
        inactive_count=0
    else
        inactive_count=$((inactive_count + 1))
    fi
    if [ $inactive_count -eq $MAX_CHECKS ]; then
        aws ec2 terminate-instances --instance-ids $INSTANCE_ID --region $REGION
        exit 0
    fi
    sleep $CHECK_INTERVAL
done
"""

    # 5. Tag Specifications
    tags = [
        {"Key": "Name", "Value": "aws-proxy"},
        {"Key": "Owner", "Value": os.getenv("USER", "unknown")},
        {"Key": "Purpose", "Value": "SOCKS5 Proxy"},
    ]

    # 6. Create Instance
    resp = client.run_instances(
        ImageId=image_id,
        InstanceType="t3.nano",
        KeyName=key_name,
        SecurityGroupIds=[sg_id],
        IamInstanceProfile={"Name": instance_profile},
        MinCount=1,
        MaxCount=1,
        TagSpecifications=[{"ResourceType": "instance", "Tags": tags}],
        UserData=user_data,
        BlockDeviceMappings=[
            {
                "DeviceName": "/dev/xvda",
                "Ebs": {"VolumeSize": 8, "VolumeType": "gp2"},
            }
        ],
    )
    instance_id = resp["Instances"][0]["InstanceId"]
    # Pylance may not recognize Instance attribute, but this is valid boto3 usage
    instance = boto3.resource("ec2", region_name=region).Instance(instance_id)
    instance.wait_until_running()
    instance.load()
    return ProxyInstance(instance.id, region, instance.public_ip_address)


def save_state(instance_id, region, public_ip):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state = {}
    if STATE_PATH.exists():
        with open(STATE_PATH) as f:
            state = json.load(f)
    state[instance_id] = {"region": region, "public_ip": public_ip}
    with open(STATE_PATH, "w") as f:
        json.dump(state, f)


def remove_state(instance_id=None):
    if not STATE_PATH.exists():
        return
    with open(STATE_PATH) as f:
        state = json.load(f)
    if instance_id:
        state.pop(instance_id, None)
    else:
        state = {}
    with open(STATE_PATH, "w") as f:
        json.dump(state, f)


def list_proxy_instances():
    client = boto3.client("ec2")
    try:
        resp = client.describe_instances(
            Filters=[
                {"Name": "tag:Purpose", "Values": ["SOCKS5 Proxy"]},
                {
                    "Name": "instance-state-name",
                    "Values": ["pending", "running", "stopping", "stopped"],
                },
            ]
        )
        instances = []
        for res in resp["Reservations"]:
            for inst in res["Instances"]:
                instance_id = inst["InstanceId"]
                region = inst.get("Placement", {}).get("AvailabilityZone", "unknown")[
                    :-1
                ]
                public_ip = inst.get("PublicIpAddress", "")
                instances.append(ProxyInstance(instance_id, region, public_ip))
        return instances
    except ClientError as e:
        print(f"Error listing instances: {e}")
        return []


def terminate_instance(instance_id, region):
    client = boto3.client("ec2", region_name=region)
    try:
        resp = client.terminate_instances(InstanceIds=[instance_id])
        return resp
    except ClientError as e:
        print(f"Error terminating instance {instance_id}: {e}")
        return None


def open_ssh_tunnel(key_path, public_ip, local_port):
    key_path = os.path.expanduser(key_path)
    ssh_cmd = [
        "ssh",
        "-i",
        key_path,
        "-C",
        "-N",
        "-D",
        str(local_port),
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=/dev/null",
        f"ec2-user@{public_ip}",
    ]
    try:
        subprocess.run(ssh_cmd, check=True)
    except subprocess.CalledProcessError as e:
        print(f"SSH tunnel failed: {e}")


def display_instances_table(instances):
    table = Table(title="AWS Proxy Instances")
    table.add_column("Instance ID", style="cyan")
    table.add_column("Public IP", style="green")
    table.add_column("Region", style="magenta")

    for inst in instances:
        table.add_row(inst.id, inst.public_ip or "N/A", inst.region)

    console = Console()
    console.print(table)
