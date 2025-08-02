import typer
from pathlib import Path

from aws_proxy import config as _config
from aws_proxy import core
from aws_proxy import utils

app = typer.Typer(help="AWS Proxy CLI - spin up SOCKS5 proxies on EC2 with ease")


@app.command("start", help="Start a new SOCKS5 proxy instance on AWS EC2")
def start(
    region: str = typer.Option(
        ...,
        "--region",
        "-r",
        help="The AWS region where the proxy instance will be created.",
    ),
    key_name: str = typer.Option(
        ..., "--key-name", "-k", help="Name of the EC2 key pair for SSH access."
    ),
    key_path: str = typer.Option(
        ..., "--key-path", "-p", help="Path to the EC2 key pair for SSH access."
    ),
    local_port: int = typer.Option(
        1080, "--local-port", "-p", help="Local port to forward for the SOCKS5 proxy."
    ),
    wait: bool = typer.Option(
        False,
        "--wait",
        "-w",
        help="Wait and maintain the SSH tunnel in the foreground.",
    ),
):
    """Creates and configures a new EC2 instance for a SOCKS5 proxy."""
    # Load defaults and override
    cfg = _config.load()
    region = region if region is not None else (cfg.default_region or "us-east-1")
    key_name = key_name if key_name is not None else (cfg.default_key or "")

    # Validate inputs
    utils.validate_region(region)
    utils.validate_key_name(region, key_name)

    typer.echo(f"[*] Starting new proxy instance in {region}...")
    ip = utils.get_public_ip()
    instance = core.create_proxy_instance(
        region=region, key_name=key_name, public_ip=ip
    )

    typer.echo(f"[+] Instance {instance.id} is running at {instance.public_ip}")
    core.save_state(instance.id, region, instance.public_ip)

    typer.echo("\n[*] SOCKS5 Proxy Connection Details:")
    typer.echo(f"    - Instance ID: {instance.id}")
    typer.echo(f"    - Public IP: {instance.public_ip}")
    typer.echo(
        f"    - SSH Command: ssh -i {key_path} -N -D {local_port} ec2-user@{instance.public_ip}\n"
    )
    typer.echo(f"Configure your application to use socks5://localhost:{local_port}")
    typer.echo("This instance will self-terminate after 1 hour of inactivity.")

    if wait:
        try:
            core.open_ssh_tunnel(key_path, instance.public_ip, local_port)
        except KeyboardInterrupt:
            typer.echo("\n[*] Keyboard interrupt detected, terminating proxy instance.")
            core.terminate_instance(instance.id, region)
            raise typer.Exit()


@app.command("stop", help="Terminate one or all running AWS-Proxy instances")
def stop(
    instance_id: str = typer.Option(
        None, "--instance-id", "-i", help="The ID of the proxy instance to terminate."
    ),
    all_instances: bool = typer.Option(
        False, "--all", "-a", help="Terminate all active proxy instances."
    ),
):
    """Shuts down proxy instances."""
    if not instance_id and not all_instances:
        typer.echo("Error: aws-proxy stop requires --instance-id or --all")
        raise typer.Exit(code=1)

    if all_instances:
        instances = core.list_proxy_instances()
        if not instances:
            typer.echo("No active proxy instances found.")
            raise typer.Exit()
        typer.echo(f"Found {len(instances)} active proxy instances.")
        confirm = typer.confirm(
            "Are you sure you want to terminate ALL proxy instances?", default=False
        )
        if not confirm:
            typer.echo("Aborted termination of all proxy instances.")
            raise typer.Exit()
        for inst in instances:
            typer.echo(f"Terminating {inst.id}...")
            core.terminate_instance(inst.id, inst.region)
        typer.echo("[+] All proxy instances terminated.")
    else:
        core.terminate_instance(instance_id, _config.load().default_region)
        typer.echo(f"[+] Instance {instance_id} terminated.")
    core.remove_state(instance_id if instance_id else None)


@app.command("list", help="List all active AWS-Proxy instances")
def list_proxies():
    """Displays running proxy instances in a table."""
    instances = core.list_proxy_instances()
    if not instances:
        typer.echo("No active proxy instances found.")
        raise typer.Exit()
    core.display_instances_table(instances)


@app.command("regions", help="List all available AWS regions for EC2")
def regions():
    """Shows AWS EC2 available regions."""
    regions = utils.get_available_regions()
    for r in regions:
        typer.echo(r)


@app.command("config", help="Get or set default AWS-Proxy configuration")
def config(
    default_key_name: Path = typer.Option(
        None,
        "--default-key-name",
        help="Set the default SSH public key name for all proxies.",
    ),
    default_key_path: Path = typer.Option(
        None,
        "--default-key-path",
        help="Set the default SSH public key path for all proxies.",
    ),
    default_region: str = typer.Option(
        None, "--default-region", help="Set the default AWS region for all proxies."
    ),
):
    """Manage local config file (~/.aws-proxy/config.yaml)."""
    cfg = _config.load()
    if default_key_name:
        cfg.default_key_name = str(default_key_name)
    if default_key_path:
        _config.validate_key_path(default_key_path)
        cfg.default_key_path = str(default_key_path)
    if default_region:
        utils.validate_region(default_region)
        cfg.default_region = default_region
    _config.save(cfg)

    typer.echo("Current AWS-Proxy Configuration:")
    typer.echo(f"  - default-region: {cfg.default_region}")
    typer.echo(f"  - default-key-name: {cfg.default_key_name}")
    typer.echo(f"  - default-key-path: {cfg.default_key_path}")


def main():
    app()


if __name__ == "__main__":
    main()
