# AWS Proxy Quick Spin - Specification

## 1. Overview
This document specifies a Python tool that creates temporary SOCKS5 proxies via AWS EC2 instances. The tool allows users to spin up a small VM in a selected geographic region, use it as a proxy, and automatically terminate the instance after 1 hour of inactivity to control costs.

## 2. Goals
- Provide a simple way to create regional SOCKS5 proxies
- Minimize costs through automatic instance termination
- Offer an intuitive command-line interface
- Ensure secure proxy connections via SSH

## 3. Functional Requirements

### 3.1 Core Functionality
- Spin up a minimal AWS EC2 instance in a user-selected region
- Configure the instance to work as a SOCKS5 proxy over SSH
- Provide simple commands to start and manage the proxy
- Automatically terminate instances after 1 hour of inactivity
- Display connection information for proxy usage

### 3.2 AWS Infrastructure
- **Instance Type**: t2.nano or t3.nano (most cost-effective)
- **AMI**: Amazon Linux 2 or Ubuntu Server LTS (latest stable version)
- **Storage**: 8GB gp2 EBS volume (or nothing at all if possible)
- **Security Group**:
  - Allow SSH (port 22) from the user's current IP
  - No other inbound ports open
- **IAM Role**: Instance profile with permission to self-terminate
- **Tags**: 
  - Name: "aws-proxy-[timestamp]"
  - Owner: identifier of the user
  - Purpose: "SOCKS5 Proxy"

### 3.3 Inactivity Detection
- Monitor active SSH connections to the instance
- Terminate if no connections exist for 60 minutes
- Implement as a background process on the instance
- Provide notifications before termination (optional)

## 4. Python Application Requirements

### 4.1 Dependencies
- Astral's uv for Python project management
- Python 3.10+
- AWS SDK for Python (boto3)
- Typer for CLI handling
- Paramiko for SSH connection verification
- PyYAML for configuration management
- tqdm for progress bars

### 4.2 Command Structure
```
aws-proxy [OPTIONS] COMMAND [ARGS]

Commands:
  start    Start a new proxy instance
  stop     Terminate a running proxy instance
  list     List active proxy instances by querying AWS API for tagged instances
  regions  List available AWS regions
  config   Configure default settings
```

### 4.3 Configuration
- Store settings in ~/.aws-proxy/config.yaml
- Support environment variables for AWS credentials
- Allow region preference configuration
- Support default SSH key specification

### 4.4 CLI Options
```bash
# Start a new proxy
aws-proxy start --region us-west-1 --key-name ~/.ssh/my_key.pub

# Start a new proxy and configure it to use a specific local port, CTRL+C will tear it down
# In this example, point your proxy settings to socks5://localhost:1080
aws-proxy start --region us-west-1 --key-name ~/.ssh/my_key.pub --local-port 1080 --wait

# List active proxies
aws-proxy list

# Stop a specific proxy
aws-proxy stop --instance-id i-1234567890abcdef0

# Stop all proxies
aws-proxy stop --all

# Configure default key
aws-proxy configure --default-key ~/.ssh/my_key.pub

# Configure default region
aws-proxy configure --default-region us-west-1
```

### 4.5 Error Handling
- Handle AWS API failures gracefully
- Validate SSH connectivity before claiming success
- Provide helpful error messages for common issues
- Handle keyboard interrupts during long operations

## 5. Implementation Details

### 5.1 Instance Initialization Flow
1. Verify AWS credentials
2. Validate selected region availability
3. Use or create security group with SSH access
4. Create instance with appropriate IAM role
5. Wait for instance to reach running state
6. Configure inactivity monitoring script
7. Display connection details to user

### 5.2 Inactivity Monitoring Script
The following script should run on the EC2 instance even if the client disconnects and log to /tmp/aws-proxy-inactivity.log

```bash
#!/bin/bash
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
```

### 5.3 User Connection Information
After successful creation, display:
- Public IP address of the instance
- Example SSH command for setting up the proxy:
  ```bash
  ssh -i /path/to/key.pem -C -N -D 1080 ec2-user@<instance-ip>
  ```
- Instructions on how to configure browser/system to use the proxy
- Reminder that the instance will self-terminate after inactivity
- Running `aws-proxy list` will show all active proxies including connection details

## 6. Security Considerations
- Use SSH key authentication only
- Use latest security updates for base AMI
- No persistent data storage on instances
- Allow specifying custom security groups for advanced users

## 7. Cost Management
- Use lowest cost instance type available in each region
- Automatic termination after 1 hour of inactivity
- Provide summary of AWS resources being created

## 8. Future Enhancements
- Support multiple proxy protocols (HTTP/HTTPS)
- Web-based management dashboard
- Integration with VPN protocols
- Pre-configured browser profiles
- Session transfer between instances
- Detailed usage tracking and reporting
- Support for spot instances for cost savings
