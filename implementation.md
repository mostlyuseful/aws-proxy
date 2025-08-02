# AWS Proxy - Implementation Guide

This document provides a detailed implementation guide for the `aws-proxy` tool, based on the specifications outlined in `spec.md`.

## 1. Project Structure

```
.
├── .gitignore
├── .python-version
├── implementation.md
├── pyproject.toml
├── README.md
├── spec.md
├── src
│   └── aws_proxy
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── core.py
│       └── utils.py
└── uv.lock
```

## 2. CLI Commands (`cli.py`)

This file will contain the main Typer application and define the command structure.

### 2.1. `start` Command

This command is the core of the `aws-proxy` tool. It creates and configures a new EC2 instance to act as a SOCKS5 proxy.

#### Requirements

- Spin up a minimal AWS EC2 instance (`t2.nano` or `t3.nano`) in a user-selected region.
- Use the latest Amazon Linux 2 or Ubuntu Server LTS AMI.
- Attach an 8GB gp2 EBS volume.
- Create or use a security group that allows SSH (port 22) from the user's current IP address.
- Assign an IAM role with permission to self-terminate.
- Tag the instance with `Name`, `Owner`, and `Purpose`.
- Handle command-line options: `--region`, `--key-name`, `--local-port`, and `--wait`.

#### Architecture & Data Handling

1.  **Get User's Public IP**: Use a service like `checkip.amazonaws.com` to get the user's current public IP for the security group.
2.  **`boto3` EC2 Resource**: Use `boto3.resource('ec2', region_name=region)` to interact with the EC2 API.
3.  **Security Group**:
    *   Check if a security group named `aws-proxy-sg` already exists.
    *   If not, create one.
    *   Authorize ingress on port 22 for the user's IP.
4.  **IAM Role & Instance Profile**:
    *   Check for an IAM role `aws-proxy-role` and instance profile `aws-proxy-instance-profile`.
    *   If they don't exist, create them with a trust policy allowing EC2 to assume the role and attach a policy that allows `ec2:TerminateInstances` on instances with a specific tag.
5.  **Instance Creation**: Call `ec2.create_instances()` with the following parameters:
    *   `ImageId`: The latest Amazon Linux 2 AMI for the specified region. This can be found using `describe_images`.
    *   `InstanceType`: `t2.nano` or `t3.nano`.
    *   `KeyName`: The name of the user's SSH key.
    *   `SecurityGroupIds`: The ID of the `aws-proxy-sg` security group.
    *   `IamInstanceProfile`: The ARN of the `aws-proxy-instance-profile`.
    *   `UserData`: The shell script from [`spec.md`](spec.md:115-147) to handle inactivity.
    *   `TagSpecifications`: Apply the `Name`, `Owner`, and `Purpose` tags.
6.  **Wait for Instance**: Use `instance.wait_until_running()` to block until the instance is ready.
7.  **SSH Tunnel (`--wait`)**:
    *   If the `--wait` flag is present, use the `subprocess` module to run `ssh -i /path/to/key.pem -C -N -D <local-port> ec2-user@<instance-ip>`.
    *   The command will be run in the foreground, and the user can terminate it with CTRL+C.
    *   Upon `KeyboardInterrupt`, the EC2 instance should be terminated.
8.  **State Management**: Store the `instance-id`, `region`, and `public-ip` in a local file like `~/.aws-proxy/state.json` for use by other commands.

#### Error Handling

- **AWS Credentials**: Catch `botocore.exceptions.NoCredentialsError`.
- **AWS Permissions**: Catch `botocore.exceptions.ClientError` and check the error code for `UnauthorizedOperation`.
- **SSH Failures**: If `--wait` is used, handle `subprocess.CalledProcessError` if the SSH command fails.
- **Timeouts**: Use a `Waiter` with a timeout when waiting for the instance to run.
- **User Input**: Validate that the specified region and key name are valid.

#### Testing Plan

- **Unit Tests**:
    - Mock all `boto3` calls (`describe_regions`, `describe_images`, `create_instances`, etc.).
    - Test the logic for creating security groups and IAM roles only if they don't exist.
    - Test the foreground SSH process management when `--wait` is used.
- **Integration Tests**:
    - Full end-to-end test: `aws-proxy start --region <test-region> --key-name <test-key> --wait --local-port 1080`.
    - Verify the instance is running and tagged correctly in the AWS console.
    - Verify the SOCKS5 proxy works on `localhost:1080`.
    - Verify that after disconnecting the SSH client, the instance self-terminates after the inactivity period.

### 2.2. `stop` Command

This command terminates one or all running `aws-proxy` instances.

#### Requirements

- Terminate a specific proxy instance using `--instance-id`.
- Terminate all active proxy instances using `--all`.
- Provide clear feedback to the user about which instances are being terminated.

#### Architecture & Data Handling

1.  **With `--instance-id`**:
    *   Use `boto3.client('ec2').terminate_instances(InstanceIds=[instance_id])`.
    *   The command should confirm that the instance has entered the `shutting-down` or `terminated` state.
2.  **With `--all`**:
    *   Use `boto3.client('ec2').describe_instances()` with a filter to find all instances with the `Purpose: SOCKS5 Proxy` tag.
    *   Collect the instance IDs from the response.
    *   If no instances are found, inform the user.
    *   If instances are found, pass the list of IDs to `terminate_instances()`.
3.  **State Management**: Remove the terminated instance(s) from the `~/.aws-proxy/state.json` file.

#### Error Handling

- **Instance Not Found**: If a specified `instance-id` does not exist, catch the `InvalidInstanceID.NotFound` error from `boto3`.
- **Permissions**: Catch `ClientError` for permission-related issues.
- **Confirmation**: For the `--all` option, consider adding a confirmation prompt (`y/N`) to prevent accidental termination of multiple instances.

#### Testing Plan

- **Unit Tests**:
    - Mock `boto3.client('ec2').describe_instances` to return a list of mock instances.
    - Mock `boto3.client('ec2').terminate_instances` and verify it's called with the correct instance IDs.
    - Test the logic for removing entries from the state file.
- **Integration Tests**:
    - Start one or more proxy instances.
    - Run `aws-proxy stop --instance-id <id>` and verify the instance is terminated.
    - Start multiple instances, run `aws-proxy stop --all`, and verify all are terminated.

### 2.3. `list` Command

This command provides a summary of all active `aws-proxy` instances.

#### Requirements

- List all active EC2 instances created by `aws-proxy`.
- Display key information: `Instance ID`, `Public IP`, `Region`, `Instance Type`, and `State`.
- The information should be presented in a clear, readable format.

#### Architecture & Data Handling

1.  **Instance Discovery**:
    *   Use `boto3.client('ec2').describe_instances()` with a filter for `tag:Purpose` with a value of `SOCKS5 Proxy`.
    *   This will retrieve all instances that have been tagged by the `aws-proxy` tool.
2.  **Data Extraction**:
    *   Iterate through the `Reservations` and `Instances` in the response.
    *   For each instance, extract the `InstanceId`, `PublicIpAddress`, `InstanceType`, `State['Name']`, and `Placement['AvailabilityZone']`.
3.  **Output Formatting**:
    *   Use the `rich.table.Table` class to create a well-formatted table.
    *   Define columns for `Instance ID`, `Public IP`, `Region`, `Type`, and `State`.
    *   Populate the table with the data extracted from the `describe_instances` call.
    *   Print the table to the console.

#### Error Handling

- **No Instances Found**: If the `describe_instances` call returns no instances, print a message like "No active proxy instances found."
- **Permissions**: Handle `ClientError` if the user does not have `ec2:DescribeInstances` permissions.

#### Testing Plan

- **Unit Tests**:
    - Mock the `describe_instances` response to test different scenarios:
        - No instances returned.
        - One instance returned.
        - Multiple instances with different states (`running`, `pending`, etc.).
    - Verify that the output table is formatted correctly.
- **Integration Tests**:
    - Start one or more proxy instances.
    - Run `aws-proxy list` and verify that the output matches the state of the running instances.
    - Stop an instance and run `list` again to ensure it's no longer listed.

### 2.4. `regions` Command

This command lists all available AWS regions for the EC2 service.

#### Requirements

- Retrieve and display a list of all AWS regions where EC2 is available.
- The list should be easy to read and use in other commands.

#### Architecture & Data Handling

1.  **Region Discovery**:
    *   Use `boto3.session.Session().get_available_regions('ec2')`.
    *   This method returns a list of strings, with each string being a region name (e.g., `us-east-1`).
2.  **Output**:
    *   Iterate through the list of regions and print each one to the console on a new line.
    *   This simple format allows for easy piping to other command-line tools if needed.

#### Error Handling

- **AWS Connection**: Although unlikely for this call, it's good practice to wrap the `boto3` call in a `try...except` block to catch potential `ClientError` exceptions in case of AWS API issues.

#### Testing Plan

- **Unit Tests**:
    - Mock `boto3.session.Session().get_available_regions` to return a predefined list of regions.
    - Verify that the output matches the mocked list.
- **Integration Tests**:
    - Run `aws-proxy regions` and check that the output contains expected region names like `us-east-1` and `eu-west-1`.
    - The test should not be too specific about the exact list, as it can change, but it should verify that a list of regions is returned.

### 2.5. `config` Command

This command allows users to set and view default settings for the `aws-proxy` tool.

#### Requirements

- Allow users to configure a `default-key` and `default-region`.
- Store these settings in a YAML file at `~/.aws-proxy/config.yaml`.
- If no arguments are provided, display the current configuration.

#### Architecture & Data Handling

1.  **Config File Path**: Define the config path as `pathlib.Path.home() / ".aws-proxy" / "config.yaml"`.
2.  **Ensure Directory Exists**: Before reading or writing, check if the `~/.aws-proxy` directory exists. If not, create it using `os.makedirs`.
3.  **Reading Configuration**:
    *   If the config file exists, open it and use `yaml.safe_load(file)` to parse it into a Python dictionary.
    *   If the file doesn't exist, start with an empty dictionary.
4.  **Updating Configuration**:
    *   If the user provides `--default-key` or `--default-region`, update the corresponding key in the dictionary.
5.  **Writing Configuration**:
    *   Open the config file in write mode (`'w'`) and use `yaml.dump(config_dict, file)` to save the updated dictionary.
6.  **Displaying Configuration**: If no arguments are given, read the configuration and print it in a user-friendly format.

#### Error Handling

- **File Permissions**: Handle `PermissionError` if the config file or directory cannot be created or written to.
- **Invalid YAML**: Handle `yaml.YAMLError` if the config file is corrupted.
- **Validation**:
    - For `--default-region`, validate that the provided region is a valid AWS region by checking against the list from `boto3.session.Session().get_available_regions('ec2')`.
    - For `--default-key`, validate that the provided path to the public key exists.

#### Testing Plan

- **Unit Tests**:
    - Use `unittest.mock.patch` to mock `pathlib.Path.home()` and file system operations (`open`, `os.makedirs`).
    - Test the following scenarios:
        - No config file exists.
        - Config file exists and is valid.
        - Config file is empty or invalid.
        - Setting a new key and region.
        - Updating an existing key and region.
- **Integration Tests**:
    - Run `aws-proxy config --default-region us-west-1` and verify the content of `~/.aws-proxy/config.yaml`.
    - Run `aws-proxy config` and verify the output.
    - Run `aws-proxy start` without a `--region` flag to ensure the default region from the config is used.
