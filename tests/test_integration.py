import subprocess
import sys


def test_cli_invocation():
    # Example: test CLI entry point, adjust as needed
    result = subprocess.run(
        [sys.executable, "-m", "aws_proxy.cli", "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "Usage" in result.stdout or "usage" in result.stdout


def test_end_to_end_proxy_flow(monkeypatch):
    # Simulate end-to-end proxy flow by mocking subprocess and boto3
    import aws_proxy.core

    # Mock boto3 client/resource
    class DummyInstance:
        def __init__(self):
            self.id = "i-123"
            self.public_ip_address = "1.2.3.4"

        def wait_until_running(self):
            pass

        def load(self):
            pass

    class DummyResource:
        def Instance(self, instance_id):  # noqa: N802
            return DummyInstance()

    class DummyClient:
        class exceptions:  # noqa: N801
            class NoSuchEntityException(Exception):  # noqa: N818
                pass

        def get_instance_profile(self, InstanceProfileName):  # noqa: N803
            raise DummyClient.exceptions.NoSuchEntityException()

        def describe_images(self, **kwargs):
            return {"Images": [{"ImageId": "ami-xyz", "CreationDate": "2020-01-01"}]}

        def describe_security_groups(self, **kwargs):
            return {"SecurityGroups": []}

        def create_security_group(self, **kwargs):
            return {"GroupId": "sg-xyz"}

        def authorize_security_group_ingress(self, **kwargs):
            pass

        def get_role(self, RoleName):  # noqa: N803
            # Simulate role exists
            return {"Role": {"RoleName": RoleName}}

        def create_role(self, RoleName, AssumeRolePolicyDocument, Description):  # noqa: N803
            return {"Role": {"RoleName": RoleName}}

        def create_policy(self, PolicyName, PolicyDocument, Description):  # noqa: N803
            return {"Policy": {"Arn": f"arn:aws:iam::123456789012:policy/{PolicyName}"}}

        def attach_role_policy(self, RoleName, PolicyArn):  # noqa: N803
            pass

        def create_instance_profile(self, InstanceProfileName):  # noqa: N803
            return {"InstanceProfile": {"InstanceProfileName": InstanceProfileName}}

        def get_user(self):
            return {"User": {"Arn": "arn:aws:iam::123456789012:user/test-user"}}

        def add_role_to_instance_profile(self, InstanceProfileName, RoleName):  # noqa: N803
            pass

        def run_instances(self, **kwargs):
            return {"Instances": [{"InstanceId": "i-123"}]}

        def terminate_instances(self, **kwargs):
            return {"TerminatingInstances": [{"InstanceId": "i-123"}]}

        def describe_instances(self, **kwargs):
            return {
                "Reservations": [
                    {
                        "Instances": [
                            {
                                "InstanceId": "i-123",
                                "Placement": {"AvailabilityZone": "us-east-1a"},
                                "PublicIpAddress": "1.2.3.4",
                            }
                        ]
                    }
                ]
            }

    monkeypatch.setattr("boto3.client", lambda *a, **kw: DummyClient())
    monkeypatch.setattr("boto3.resource", lambda *a, **kw: DummyResource())

    # Create proxy instance
    inst = aws_proxy.core.create_proxy_instance("us-east-1", "testkey", "1.2.3.4")
    assert inst.id == "i-123"
    assert inst.region == "us-east-1"
    assert inst.public_ip == "1.2.3.4"

    # Save and list state
    aws_proxy.core.save_state(inst.id, inst.region, inst.public_ip)
    instances = aws_proxy.core.list_proxy_instances()
    assert any(i.id == "i-123" for i in instances)

    # Terminate instance
    resp = aws_proxy.core.terminate_instance(inst.id, inst.region)
    if resp is not None:
        assert resp["TerminatingInstances"][0]["InstanceId"] == "i-123"

    # Remove state
    aws_proxy.core.remove_state(inst.id)
