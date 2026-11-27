# Installing Tidewater

## System requirements

Tidewater runs on 64-bit Linux and macOS. Windows is supported only through WSL2. The minimum recommended hardware for a production node is 4 CPU cores, 16 GB of memory and SSD storage. The server refuses to start if the data directory is on a filesystem with less than 2 GB of free space.

## Package install

On Debian and Ubuntu, add the repository and install the package:

    curl -fsSL https://packages.tidewater.example/key.gpg | sudo gpg --dearmor -o /usr/share/keyrings/tidewater.gpg
    sudo apt install tidewater

The package creates a `tidewater` system user, installs a systemd unit named `tidewaterd.service` and places the configuration file at `/etc/tidewater/tidewater.toml`. Data is written to `/var/lib/tidewater` by default.

## Docker

The official image is published as `tidewater/server`. A single-node container needs one volume and one port:

    docker run -d -p 8428:8428 -v tw-data:/var/lib/tidewater tidewater/server:2.4

Port 8428 serves both the HTTP write API and the query API. Cluster nodes additionally talk to each other on port 8429, which should never be exposed to the public internet.

## First start

After the first start, the server prints a one-time bootstrap token to its log. Use it to create the initial administrator account:

    tw admin create --token <bootstrap-token> --name root

The bootstrap token expires 30 minutes after the server starts. If it expires before you use it, restart the server to generate a new one.

## Upgrading

Upgrades between minor versions are done in place: stop the service, install the new package, start the service. Skipping a major version is not supported; to go from 1.x to 3.x you must upgrade to the latest 2.x release first and let it finish migrating the on-disk format.
