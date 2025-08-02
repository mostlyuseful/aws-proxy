# aws-proxy

A simple CLI tool to quickly spin up a SOCKS5 proxy on an EC2 instance in the region of your choice.

## Setup

This project uses `uv` for dependency management. You don't need to install the program explicitly, running `uv run...` will automatically handle dependencies and virtual environment creation.

## Usage

1.  **Start the proxy VM:**

    The `start` command will create a new EC2 instance and configure it as a SOCKS5 proxy. It will also create an SSH tunnel to the instance if you supply `--wait` so the proxy is available on `localhost:1080`.

    ```bash
    uv run aws-proxy start --region <aws-region> --key-name <your-ssh-key-name> --key-path <path/to/your/key.pem> --wait
    ```

    The key name must match the SSH key name you specified in the target region when setting it up in the AWS console. If you haven't done this yet, you'll need to create a new key pair in the AWS console and download the private key file.

2.  **Connect to the proxy:**

    Configure your browser to use the SOCKS5 proxy at `localhost:1080`. Alternatively, launch a new browser instance with the proxy settings:

    ```bash
    chromium --user-data-dir="$(mktemp -d)" --proxy-server="socks5://localhost:1080" https://www.showmyip.com/

There are more commands available, which you can explore by running `uv run aws-proxy --help`.
