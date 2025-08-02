# AWS-Proxy CLI Architecture

This document defines the complete command-line interface for the `aws-proxy` tool, based on `Typer`.

## 1. Overall Usage

```bash
aws-proxy [OPTIONS] COMMAND [ARGS]
```

## 2. Commands

### 2.1. `start`

Starts a new SOCKS5 proxy on a dedicated EC2 instance.

**Usage:**

```bash
aws-proxy start --region <aws-region> --key-name <your-key-name> [OPTIONS]
```

**Options:**

- `--region` (str): The AWS region to create the instance in. **[Required]**
  - *Help Text:* "The AWS region where the proxy instance will be created."
- `--key-name` (str): The name of the AWS EC2 key pair to use for SSH access. **[Required]**
  - *Help Text:* "Name of the EC2 key pair for SSH access."
- `--local-port` (int): The local port to use for the SOCKS5 proxy tunnel. **[Optional, Default: 1080]**
  - *Help Text:* "Local port to forward for the SOCKS5 proxy."
- `--wait` (bool): If set, the command will block and maintain the SSH tunnel until interrupted (Ctrl+C). **[Optional, Default: False]**
  - *Help Text:* "Wait and maintain the SSH tunnel in the foreground."

### 2.2. `stop`

Terminates one or all running `aws-proxy` instances.

**Usage:**

```bash
aws-proxy stop (--instance-id <instance-id> | --all)
```

**Options:**

- `--instance-id` (str): The ID of a specific proxy instance to terminate. **[Optional]**
  - *Help Text:* "The ID of the proxy instance to terminate."
- `--all` (bool): If set, terminates all active `aws-proxy` instances. **[Optional, Default: False]**
  - *Help Text:* "Terminate all active proxy instances."

### 2.3. `list`

Lists all active `aws-proxy` instances.

**Usage:**

```bash
aws-proxy list
```

**Options:**

(None)

### 2.4. `regions`

Displays a list of all available AWS regions for EC2.

**Usage:**

```bash
aws-proxy regions
```

**Options:**

(None)

### 2.5. `config`

Manages the local configuration for the `aws-proxy` tool.

**Usage:**

```bash
aws-proxy config [OPTIONS]
```

**Options:**

- `--default-key` (Path): The file path to the default public SSH key to use. **[Optional]**
  - *Help Text:* "Set the default SSH public key path for all proxies."
- `--default-region` (str): The default AWS region to use for all proxies. **[Optional]**
  - *Help Text:* "Set the default AWS region for all proxies."

## 3. Validation Rules

- **`--region`**: Must be a valid AWS region name. Checked against `boto3.session.Session().get_available_regions('ec2')`.
- **`--key-name`**: Must be an existing EC2 key pair name in the specified region.
- **`--local-port`**: Must be a valid and available TCP port (1-65535).
- **`--instance-id`**: Must match the format `i-[a-f0-9]{17}`.
- **`--default-key`**: The file path must exist on the local filesystem.

## 4. Error Messages

- **Authentication:** "AWS credentials not found. Please configure your environment with `aws configure` or set environment variables."
- **Permissions:** "You do not have sufficient permissions to perform this action. (Error: `[AWS Error Code]`)"
- **Invalid Region:** "Invalid AWS region: `[region]`. Use `aws-proxy regions` to see a list of available regions."
- **Key Not Found:** "Key pair `[key-name]` not found in region `[region]`."
- **SSH Failure:** "Failed to establish SSH connection to `[instance-ip]`. Please check your key file and network settings."
- **Instance Not Found:** "Instance `[instance-id]` not found."
- **Missing Argument (`stop`):** "`aws-proxy stop` requires either `--instance-id` or `--all`."

## 5. Integration Points

- **`start`**:
    - Calls `config.py` to load default region and key.
    - Calls `core.py` to handle AWS resource creation (security group, IAM role, EC2 instance).
    - Calls `utils.py` to get the user's public IP.
    - Manages state in `~/.aws-proxy/state.json`.
- **`stop`**:
    - Calls `core.py` to terminate EC2 instances.
    - Manages state in `~/.aws-proxy/state.json`.
- **`list`**:
    - Calls `core.py` to describe tagged EC2 instances.
- **`regions`**:
    - Calls `utils.py` to get the list of available regions from `boto3`.
- **`config`**:
    - Manages settings in `~/.aws-proxy/config.yaml`.

## 6. Example Output Snippets

### `start` Success

```
[*] Starting new proxy instance in us-west-1...
[+] Instance i-0123456789abcdef0 is running at 54.123.45.67.
[*]
[*] SOCKS5 Proxy Connection Details:
[*]   - Instance ID: i-0123456789abcdef0
[*]   - Public IP: 54.123.45.67
[*]   - SSH Command: ssh -i /path/to/key.pem -N -D 1080 ec2-user@54.123.45.67
[*]
[*] Configure your application to use socks5://localhost:1080
[*] This instance will self-terminate after 1 hour of inactivity.
```

### `list` Output

```
Active AWS Proxy Instances:
+---------------------+----------------+-------------+----------+---------+
| Instance ID         | Public IP      | Region      | Type     | State   |
+---------------------+----------------+-------------+----------+---------+
| i-0123456789abcdef0 | 54.123.45.67   | us-west-1   | t2.nano  | running |
| i-fedcba9876543210  | 34.98.76.54    | eu-central-1| t2.nano  | running |
+---------------------+----------------+-------------+----------+---------+
```

### `list` No Instances

```
No active proxy instances found.
```

### `stop --all`

```
Found 2 active proxy instances.
Terminating i-0123456789abcdef0...
Terminating i-fedcba9876543210...
[+] All proxy instances terminated.
```

### `regions` Output

```
us-east-1
us-east-2
us-west-1
us-west-2
...
```

### `config` Output

```
Current AWS-Proxy Configuration:
  - default-region: us-west-1
  - default-key: /home/user/.ssh/aws-key.pub
