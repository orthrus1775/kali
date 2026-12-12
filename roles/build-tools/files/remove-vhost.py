#!/usr/bin/env python3
"""Disable and delete an Apache or nginx vhost created by create-vhost.

Removes the sites-available config, sites-enabled symlink, per-domain SSL
store, and /var/www/<domain> docroot. Does not delete certificates in
~/certs (those come from image build / certmaker).

Run on the target host as root, e.g.:
    remove-vhost.py example-testing.com --backend nginx
    remove-vhost.py example-testing.com --backend apache
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys

APACHE_SSL_STORE = "/etc/apache2/ssl"
NGINX_SSL_STORE = "/etc/nginx/ssl"


def run(cmd, check=True):
    subprocess.run(cmd, check=check)


def rm_path(path):
    path = pathlib.Path(path)
    if path.is_symlink() or path.is_file():
        path.unlink()
        print(f"    removed {path}")
        return True
    if path.is_dir():
        shutil.rmtree(path)
        print(f"    removed {path}/")
        return True
    print(f"    skip (missing) {path}")
    return False


def remove_apache_vhost(domain):
    site = f"{domain}.conf"
    run(["a2dissite", site], check=False)
    rm_path(f"/etc/apache2/sites-enabled/{site}")
    rm_path(f"/etc/apache2/sites-available/{site}")
    rm_path(pathlib.Path(APACHE_SSL_STORE) / domain)
    rm_path(f"/var/www/{domain}")
    run(["systemctl", "reload", "apache2"])


def remove_nginx_vhost(domain):
    rm_path(f"/etc/nginx/sites-enabled/{domain}")
    rm_path(f"/etc/nginx/sites-available/{domain}")
    rm_path(pathlib.Path(NGINX_SSL_STORE) / domain)
    rm_path(f"/var/www/{domain}")
    run(["nginx", "-t"])
    run(["systemctl", "reload", "nginx"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain")
    parser.add_argument("--backend", choices=["apache", "nginx"], default="nginx",
                        help="Web server backend to tear down (default: nginx)")
    args = parser.parse_args()

    if os.geteuid() != 0:
        sys.exit("Run as root (sudo).")

    if args.backend == "apache":
        remove_apache_vhost(args.domain)
    else:
        remove_nginx_vhost(args.domain)

    print(f"[+] {args.backend} vhost for {args.domain} removed.")


if __name__ == "__main__":
    main()
